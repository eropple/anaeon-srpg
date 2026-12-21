#include "Anaeon/gym.hpp"

#include <algorithm>
#include <cstddef>
#include <map>
#include <optional>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace Anaeon {
namespace {

// Unicode White_Space in UTF-8, independent of the process locale.
bool is_blank(std::string_view text) {
    constexpr std::string_view whitespace[] = {
        " ",      "\t",     "\n",     "\r",     "\f",     "\v",     "\xc2\x85", "\u00a0", "\u1680",
        "\u2000", "\u2001", "\u2002", "\u2003", "\u2004", "\u2005", "\u2006",   "\u2007", "\u2008",
        "\u2009", "\u200a", "\u2028", "\u2029", "\u202f", "\u205f", "\u3000"};
    while (!text.empty()) {
        const auto match = std::ranges::find_if(
            whitespace, [text](std::string_view space) { return text.starts_with(space); });
        if (match == std::end(whitespace))
            return false;
        text.remove_prefix(match->size());
    }
    return true;
}

// Matches Position.ToString() in Position.cs, e.g. "(3, 2)".
std::string position_text(Position position) {
    return "(" + std::to_string(position.x) + ", " + std::to_string(position.y) + ")";
}

// Matches the record ToString() of Bounds in Bounds.cs, e.g. "Bounds { X = 0, Y = 0, Width = 8,
// Height = 8 }".
std::string bounds_text(Bounds bounds) {
    return "Bounds { X = " + std::to_string(bounds.x) + ", Y = " + std::to_string(bounds.y) +
           ", Width = " + std::to_string(bounds.width) +
           ", Height = " + std::to_string(bounds.height) + " }";
}

using TerrainLookup = std::map<std::string, TerrainDefinition>;
using ItemLookup = std::map<std::string, ItemDefinition>;
using TerrainGrid = std::vector<std::vector<TerrainDefinition>>;

// Mirrors Battle.BuildDefinitionLookup in Battle.cs: one definition per id, ids not blank.
template <class Definition>
Result<std::map<std::string, Definition>>
build_definition_lookup(const std::vector<Definition>& definitions, const char* definitionKind,
                        const std::string& scenarioName) {
    std::map<std::string, Definition> lookup;
    for (const Definition& definition : definitions) {
        const std::string& id = definition.id.value;
        if (is_blank(id)) {
            return Result<std::map<std::string, Definition>>{Error{"Scenario '" + scenarioName +
                                                                   "': a " + definitionKind +
                                                                   " definition has a blank id."}};
        }
        if (!lookup.emplace(id, definition).second) {
            return Result<std::map<std::string, Definition>>{
                Error{std::string{"Scenario '"}
                          .append(scenarioName)
                          .append("': ")
                          .append(definitionKind)
                          .append(" definition id '")
                          .append(id)
                          .append("' is defined more than once.")}};
        }
    }
    return Result<std::map<std::string, Definition>>{std::move(lookup)};
}

// Mirrors Battle.ValidateBoardBounds in Battle.cs. The subtraction form avoids the overflow the
// direct board.x + board.width comparison could hit.
std::optional<Error> validate_board_bounds(const BattleScenario& scenario, Bounds mapBounds) {
    const Bounds& board = scenario.board_bounds;
    if (board.width <= 0 || board.height <= 0) {
        return Error{"Scenario '" + scenario.name + "' board bounds " + bounds_text(board) +
                     " must have a positive width and height."};
    }
    if (board.x < 0 || board.y < 0 || board.x > mapBounds.width - board.width ||
        board.y > mapBounds.height - board.height) {
        return Error{"Scenario '" + scenario.name + "' board bounds " + bounds_text(board) +
                     " must lie within the map bounds " + bounds_text(mapBounds) + "."};
    }
    return std::nullopt;
}

// Mirrors Battle.ResolveTerrain in Battle.cs, row-major with terrain[y][x].
Result<TerrainGrid> resolve_terrain(const BattleScenario& scenario,
                                    const TerrainLookup& terrainById) {
    const std::size_t rows = scenario.terrain.size();
    const std::size_t columns = rows == 0 ? 0 : scenario.terrain.front().size();
    if (rows == 0 || columns == 0) {
        return Result<TerrainGrid>{Error{"Scenario '" + scenario.name +
                                         "' has an empty terrain grid of " + std::to_string(rows) +
                                         " rows by " + std::to_string(columns) + " columns."}};
    }

    if (!std::in_range<int>(rows) || !std::in_range<int>(columns)) {
        return {
            Error{"Scenario '" + scenario.name + "': terrain dimensions exceed coordinate range."}};
    }
    const Bounds mapBounds{0, 0, static_cast<int>(columns), static_cast<int>(rows)};
    if (const std::optional<Error> failure = validate_board_bounds(scenario, mapBounds)) {
        return Result<TerrainGrid>{*failure};
    }

    TerrainGrid resolved;
    resolved.reserve(rows);
    for (std::size_t y = 0; y < rows; ++y) {
        const std::vector<TerrainId>& sourceRow = scenario.terrain[y];
        if (sourceRow.size() != columns) {
            return {Error{"Scenario '" + scenario.name + "': inconsistent terrain width at row " +
                          std::to_string(y)}};
        }
        std::vector<TerrainDefinition> resolvedRow;
        resolvedRow.reserve(columns);
        for (std::size_t x = 0; x < columns; ++x) {
            const Position position{static_cast<int>(x), static_cast<int>(y)};
            const TerrainId& terrainId = sourceRow[x];
            if (is_blank(terrainId.value)) {
                return Result<TerrainGrid>{Error{"Scenario '" + scenario.name + "': terrain at " +
                                                 position_text(position) + " is blank."}};
            }
            const auto definition = terrainById.find(terrainId.value);
            if (definition == terrainById.end()) {
                return Result<TerrainGrid>{Error{
                    "Scenario '" + scenario.name + "': terrain at " + position_text(position) +
                    " references unknown terrain id '" + terrainId.value + "'."}};
            }
            resolvedRow.push_back(definition->second);
        }
        resolved.push_back(std::move(resolvedRow));
    }
    return Result<TerrainGrid>{std::move(resolved)};
}

struct UnitTables {
    std::vector<Unit> units;
    std::map<Position, std::size_t> occupants;
    std::map<UnitId, Position> positions;
};

// Mirrors Battle.ResolveUnits and Battle.ResolveInventory in Battle.cs, in the same check order.
Result<UnitTables> resolve_units(const BattleScenario& scenario, const ItemLookup& itemById) {
    UnitTables tables;
    for (const UnitPlacement& placement : scenario.units) {
        const Position& position = placement.position;
        const std::string& id = placement.id.value;
        if (is_blank(id)) {
            return Result<UnitTables>{Error{"Scenario '" + scenario.name +
                                            "': the unit placement at " + position_text(position) +
                                            " has a blank id."}};
        }
        if (!scenario.board_bounds.contains(position)) {
            return Result<UnitTables>{Error{"Scenario '" + scenario.name + "': unit '" + id +
                                            "' is placed at " + position_text(position) +
                                            ", which is outside the board bounds " +
                                            bounds_text(scenario.board_bounds) + "."}};
        }
        if (const auto firstPlacement = tables.positions.find(placement.id);
            firstPlacement != tables.positions.end()) {
            return Result<UnitTables>{Error{"Scenario '" + scenario.name + "': unit id '" + id +
                                            "' is used by the placements at " +
                                            position_text(firstPlacement->second) + " and " +
                                            position_text(position) + "."}};
        }
        if (const auto occupant = tables.occupants.find(position);
            occupant != tables.occupants.end()) {
            return Result<UnitTables>{
                Error{"Scenario '" + scenario.name + "': unit '" + id + "' is placed at " +
                      position_text(position) + ", where unit '" +
                      tables.units[occupant->second].id.value + "' is already placed."}};
        }
        if (is_blank(placement.character_name)) {
            return Result<UnitTables>{Error{"Scenario '" + scenario.name + "': unit '" + id +
                                            "' has a blank character name."}};
        }

        std::vector<ItemDefinition> inventory;
        inventory.reserve(placement.item_ids.size());
        for (const ItemId& itemId : placement.item_ids) {
            if (is_blank(itemId.value)) {
                return Result<UnitTables>{Error{"Scenario '" + scenario.name + "': unit '" + id +
                                                "' has a blank item id."}};
            }
            const auto item = itemById.find(itemId.value);
            if (item == itemById.end()) {
                return Result<UnitTables>{Error{"Scenario '" + scenario.name + "': unit '" + id +
                                                "' references unknown item id '" + itemId.value +
                                                "'."}};
            }
            inventory.push_back(item->second);
        }

        tables.positions.emplace(placement.id, position);
        tables.occupants.emplace(position, tables.units.size());
        tables.units.push_back(
            Unit{placement.id, Character{placement.character_name, std::move(inventory)}});
    }
    return Result<UnitTables>{std::move(tables)};
}

} // namespace

bool Bounds::contains(Position position) const {
    const bool withinColumns = position.x >= x && position.x < static_cast<long long>(x) + width;
    const bool withinRows = position.y >= y && position.y < static_cast<long long>(y) + height;
    return withinColumns && withinRows;
}

// Mirrors the Battle constructor in Battle.cs, including the order in which content is checked.
Result<Battle> Battle::create(const BattleScenario& scenario,
                              const std::vector<TerrainDefinition>& terrain,
                              const std::vector<ItemDefinition>& items) {
    if (is_blank(scenario.name)) {
        return Result<Battle>{Error{"Scenario name must not be blank."}};
    }

    const auto terrainById = build_definition_lookup(terrain, "terrain", scenario.name);
    if (!terrainById) {
        return Result<Battle>{terrainById.error()};
    }

    const auto itemById = build_definition_lookup(items, "item", scenario.name);
    if (!itemById) {
        return Result<Battle>{itemById.error()};
    }

    const auto resolvedTerrain = resolve_terrain(scenario, terrainById.value());
    if (!resolvedTerrain) {
        return Result<Battle>{resolvedTerrain.error()};
    }

    const auto unitTables = resolve_units(scenario, itemById.value());
    if (!unitTables) {
        return Result<Battle>{unitTables.error()};
    }

    Battle battle;
    battle.name_ = scenario.name;
    battle.map_ = Bounds{0, 0, static_cast<int>(resolvedTerrain.value().front().size()),
                         static_cast<int>(resolvedTerrain.value().size())};
    battle.board_ = scenario.board_bounds;
    battle.terrain_ = resolvedTerrain.value();
    battle.units_ = unitTables.value().units;
    battle.occupants_ = unitTables.value().occupants;
    battle.positions_ = unitTables.value().positions;
    return Result<Battle>{std::move(battle)};
}

// Mirrors BattleMap.TerrainAt in BattleMap.cs: every square within the map bounds can be read.
Result<TerrainDefinition> Battle::terrain_at(Position position) const {
    if (!map_.contains(position)) {
        return Result<TerrainDefinition>{Error{"Position " + position_text(position) +
                                               " is outside the map bounds " + bounds_text(map_) +
                                               "."}};
    }
    return Result<TerrainDefinition>{
        terrain_[static_cast<std::size_t>(position.y)][static_cast<std::size_t>(position.x)]};
}

// Mirrors BattleMap.UnitAt in BattleMap.cs: squares outside the board never hold a unit.
const Unit* Battle::unit_at(Position position) const& {
    const auto occupant = occupants_.find(position);
    if (occupant == occupants_.end()) {
        return nullptr;
    }
    return &units_[occupant->second];
}

// Mirrors BattleMap.PositionOf in BattleMap.cs.
std::optional<Position> Battle::position_of(const UnitId& id) const {
    const auto found = positions_.find(id);
    if (found == positions_.end()) {
        return std::nullopt;
    }
    return found->second;
}

// Value parameters make the stored snapshots independent of the caller's collections, matching the
// GymLoader constructor snapshot in GymLoader.cs.
GymLoader::GymLoader(std::vector<BattleScenario> scenarios, std::vector<TerrainDefinition> terrain,
                     std::vector<ItemDefinition> items)
    : scenarios_(std::move(scenarios)), terrain_(std::move(terrain)), items_(std::move(items)) {
}

// Mirrors GymLoader.Load in GymLoader.cs: exact, case-sensitive name match against one scenario.
Result<Battle> GymLoader::load(const std::string& name) const {
    if (is_blank(name)) {
        return Result<Battle>{Error{"Gym name must not be blank."}};
    }

    const BattleScenario* match = nullptr;
    for (const BattleScenario& scenario : scenarios_) {
        if (scenario.name != name) {
            continue;
        }
        if (match != nullptr) {
            return Result<Battle>{Error{"Gym name '" + name +
                                        "' is ambiguous because more than one scenario uses it."}};
        }
        match = &scenario;
    }

    if (match == nullptr) {
        std::string knownNames = "none";
        for (std::size_t index = 0; index < scenarios_.size(); ++index) {
            knownNames += index == 0 ? "'" : ", '";
            knownNames += scenarios_[index].name;
            knownNames += '\'';
        }
        return Result<Battle>{
            Error{"Unknown gym name '" + name + "'. Known gym names: " + knownNames + "."}};
    }

    return Battle::create(*match, terrain_, items_);
}

} // namespace Anaeon
