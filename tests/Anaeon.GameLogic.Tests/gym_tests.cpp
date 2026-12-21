// Loading named gyms from in-memory scenarios, and the invalid scenarios and names the loader must
// reject.

#include <catch2/catch_test_macros.hpp>

#include "Anaeon/gym.hpp"

#include <cstddef>
#include <initializer_list>
#include <limits>
#include <optional>
#include <string>
#include <utility>
#include <vector>

using namespace Anaeon;

namespace {

// The ways a scenario can be invalid. Each one must be rejected by naming the failing input.
enum class ScenarioDefect : unsigned char {
    DuplicateUnitId,
    DuplicateSquare,
    UnitOnScenery,
    UnitEastOfMap,
    UnitWestOfMap,
    BoardBeyondMap,
    BoardHasNoArea,
    BoardStartsBeforeMap,
    MissingTerrain,
    MissingItem,
};

using TerrainGrid = std::vector<std::vector<TerrainId>>;

std::vector<TerrainDefinition> terrainPalette() {
    return {TerrainDefinition{TerrainId{"grass"}},  TerrainDefinition{TerrainId{"wall"}},
            TerrainDefinition{TerrainId{"water"}},  TerrainDefinition{TerrainId{"ford"}},
            TerrainDefinition{TerrainId{"planks"}}, TerrainDefinition{TerrainId{"cliff"}}};
}

std::vector<ItemDefinition> itemPalette() {
    return {ItemDefinition{ItemId{"sword"}}, ItemDefinition{ItemId{"potion"}},
            ItemDefinition{ItemId{"lance"}}, ItemDefinition{ItemId{"axe"}}};
}

// Builds a terrain grid indexed terrain[y][x] from one row of terrain ids per line.
TerrainGrid grid(std::initializer_list<std::initializer_list<const char*>> rows) {
    TerrainGrid resolved;
    resolved.reserve(rows.size());
    for (const std::initializer_list<const char*>& row : rows) {
        std::vector<TerrainId> resolvedRow;
        resolvedRow.reserve(row.size());
        for (const char* terrainId : row) {
            resolvedRow.push_back(TerrainId{terrainId});
        }
        resolved.push_back(std::move(resolvedRow));
    }
    return resolved;
}

UnitPlacement placement(UnitId id, std::string characterName, int x, int y,
                        std::vector<ItemId> itemIds = {}) {
    return UnitPlacement{std::move(id), std::move(characterName), Position{x, y},
                         std::move(itemIds)};
}

TerrainGrid crossingTerrain() {
    return grid({{"wall", "wall", "wall", "wall", "wall"},
                 {"wall", "ford", "ford", "ford", "wall"},
                 {"wall", "ford", "ford", "ford", "wall"},
                 {"water", "water", "water", "water", "water"}});
}

TerrainGrid bridgeTerrain() {
    return grid({{"cliff", "planks", "planks", "cliff"},
                 {"cliff", "planks", "planks", "cliff"},
                 {"cliff", "planks", "planks", "cliff"}});
}

TerrainGrid cornersTerrain() {
    return grid({{"wall", "wall", "wall", "wall", "wall"},
                 {"wall", "grass", "grass", "grass", "wall"},
                 {"wall", "grass", "grass", "grass", "wall"},
                 {"wall", "wall", "wall", "wall", "wall"}});
}

TerrainGrid brokenTerrain() {
    return grid({{"wall", "grass", "grass", "wall"},
                 {"wall", "grass", "grass", "wall"},
                 {"wall", "grass", "grass", "wall"}});
}

BattleScenario crossingScenario() {
    return {"Crossing",
            crossingTerrain(),
            Bounds{1, 1, 3, 2},
            {placement(UnitId{"scout"}, "Pip", 1, 1, {ItemId{"sword"}, ItemId{"potion"}}),
             placement(UnitId{"knight"}, "Roland", 3, 2, {ItemId{"lance"}})}};
}

BattleScenario bridgeScenario() {
    return {"Bridge",
            bridgeTerrain(),
            Bounds{1, 0, 2, 3},
            {placement(UnitId{"raider"}, "Vex", 1, 0, {ItemId{"axe"}}),
             placement(UnitId{"mage"}, "Ise", 2, 2)}};
}

std::vector<UnitPlacement> cornerUnits() {
    return {placement(UnitId{"scout"}, "Pip", 1, 1), placement(UnitId{"knight"}, "Roland", 3, 1),
            placement(UnitId{"archer"}, "Mara", 1, 2), placement(UnitId{"mage"}, "Ise", 3, 2)};
}

BattleScenario cornersScenario(const std::vector<UnitPlacement>& extraUnits = {}) {
    std::vector<UnitPlacement> units = cornerUnits();
    units.insert(units.end(), extraUnits.begin(), extraUnits.end());
    return {"Corners", cornersTerrain(), Bounds{1, 1, 3, 2}, std::move(units)};
}

BattleScenario namedScenario(std::string name) {
    return {std::move(name),
            grid({{"grass", "grass"}, {"grass", "grass"}}),
            Bounds{0, 0, 2, 2},
            {placement(UnitId{"scout"}, "Pip", 0, 0)}};
}

BattleScenario brokenScenario() {
    return {"Broken",
            brokenTerrain(),
            Bounds{1, 0, 2, 3},
            {placement(UnitId{"scout"}, "Pip", 1, 0, {ItemId{"sword"}}),
             placement(UnitId{"knight"}, "Roland", 2, 2, {ItemId{"lance"}})}};
}

BattleScenario brokenScenarioWith(ScenarioDefect defect) {
    BattleScenario scenario = brokenScenario();
    switch (defect) {
    case ScenarioDefect::DuplicateUnitId:
        scenario.units = {placement(UnitId{"scout"}, "Pip", 1, 0),
                          placement(UnitId{"scout"}, "Bo", 2, 2)};
        break;
    // knight is the unit whose placement collides with the unit already on its square.
    case ScenarioDefect::DuplicateSquare:
        scenario.units = {placement(UnitId{"scout"}, "Pip", 1, 1),
                          placement(UnitId{"knight"}, "Roland", 1, 1)};
        break;
    case ScenarioDefect::UnitOnScenery:
        scenario.units = {placement(UnitId{"scout"}, "Pip", 0, 0)};
        break;
    case ScenarioDefect::UnitEastOfMap:
        scenario.units = {placement(UnitId{"scout"}, "Pip", 4, 1)};
        break;
    case ScenarioDefect::UnitWestOfMap:
        scenario.units = {placement(UnitId{"scout"}, "Pip", -1, 1)};
        break;
    case ScenarioDefect::BoardBeyondMap:
        scenario.board_bounds = Bounds{1, 0, 4, 3};
        break;
    case ScenarioDefect::BoardHasNoArea:
        scenario.board_bounds = Bounds{1, 0, 0, 3};
        break;
    case ScenarioDefect::BoardStartsBeforeMap:
        scenario.board_bounds = Bounds{-1, 0, 2, 3};
        break;
    case ScenarioDefect::MissingTerrain:
        scenario.terrain = grid({{"wall", "grass", "grass", "wall"},
                                 {"wall", "lava", "grass", "wall"},
                                 {"wall", "grass", "grass", "wall"}});
        break;
    case ScenarioDefect::MissingItem:
        scenario.units = {
            placement(UnitId{"scout"}, "Pip", 1, 0, {ItemId{"sword"}, ItemId{"phoenix-down"}})};
        break;
    }
    return scenario;
}

GymLoader makeLoader(std::vector<BattleScenario> scenarios) {
    return GymLoader{std::move(scenarios), terrainPalette(), itemPalette()};
}

// Returns the loaded battle, failing the test if the loader rejects the name.
Battle requireLoad(const GymLoader& loader, const std::string& name) {
    Result<Battle> loaded = loader.load(name);
    REQUIRE(static_cast<bool>(loaded));
    return std::move(loaded).value();
}

// Returns the loader's error message, failing the test if the name loads.
std::string requireError(const GymLoader& loader, const std::string& name) {
    Result<Battle> loaded = loader.load(name);
    REQUIRE(!static_cast<bool>(loaded));
    return loaded.error().message;
}

void requireRejected(const GymLoader& loader, const std::string& name,
                     const std::string& expectedInMessage) {
    const std::string message = requireError(loader, name);
    REQUIRE(message.find(expectedInMessage) != std::string::npos);
}

TerrainDefinition requireTerrainAt(const Battle& battle, Position position) {
    Result<TerrainDefinition> found = battle.terrain_at(position);
    REQUIRE(static_cast<bool>(found));
    return found.value();
}

const Unit* requireUnitAt(const Battle& battle, Position position) {
    const Unit* unit = battle.unit_at(position);
    REQUIRE(unit != nullptr);
    return unit;
}

void requireUnitAt(const Battle& battle, const char* unitId, const char* characterName, int x,
                   int y) {
    const Position position{x, y};
    const Unit* unit = battle.unit_at(position);
    REQUIRE(unit != nullptr);
    REQUIRE(unit->id == UnitId{unitId});
    REQUIRE(unit->character.name == characterName);
    REQUIRE(battle.position_of(unit->id) == position);
}

void requireCarries(const Unit& unit, const std::vector<ItemId>& expectedItemIds) {
    REQUIRE(unit.character.inventory.size() == expectedItemIds.size());
    for (std::size_t index = 0; index < expectedItemIds.size(); ++index) {
        REQUIRE(unit.character.inventory[index].id == expectedItemIds[index]);
    }
}

} // namespace

TEST_CASE("Gym loader loads exact gyms") {
    GymLoader loader = makeLoader({crossingScenario(), bridgeScenario()});

    Battle crossing = requireLoad(loader, "Crossing");
    Battle bridge = requireLoad(loader, "Bridge");

    REQUIRE(requireTerrainAt(crossing, Position{2, 1}).id == TerrainId{"ford"});
    REQUIRE(requireTerrainAt(crossing, Position{4, 3}).id == TerrainId{"water"});
    const Unit* scout = requireUnitAt(crossing, Position{1, 1});
    REQUIRE(scout->id == UnitId{"scout"});
    REQUIRE(scout->character.name == "Pip");
    requireCarries(*scout, {ItemId{"sword"}, ItemId{"potion"}});
    const Unit* knight = requireUnitAt(crossing, Position{3, 2});
    REQUIRE(knight->id == UnitId{"knight"});
    REQUIRE(knight->character.name == "Roland");
    requireCarries(*knight, {ItemId{"lance"}});

    REQUIRE(requireTerrainAt(bridge, Position{1, 0}).id == TerrainId{"planks"});
    REQUIRE(requireTerrainAt(bridge, Position{0, 0}).id == TerrainId{"cliff"});
    const Unit* raider = requireUnitAt(bridge, Position{1, 0});
    REQUIRE(raider->id == UnitId{"raider"});
    REQUIRE(raider->character.name == "Vex");
    requireCarries(*raider, {ItemId{"axe"}});
    const Unit* mage = requireUnitAt(bridge, Position{2, 2});
    REQUIRE(mage->id == UnitId{"mage"});
    REQUIRE(mage->character.name == "Ise");
    requireCarries(*mage, {});

    // Neither battle holds anything that was placed in the other gym.
    REQUIRE(crossing.unit_at(Position{1, 0}) == nullptr);
    REQUIRE(bridge.unit_at(Position{1, 1}) == nullptr);
    REQUIRE(!crossing.position_of(UnitId{"raider"}).has_value());
    REQUIRE(!bridge.position_of(UnitId{"scout"}).has_value());
}

TEST_CASE("Units iterate in placement order rather than ID order") {
    const auto battle = requireLoad(makeLoader({crossingScenario()}), "Crossing");
    REQUIRE(battle.units().size() == 2);
    REQUIRE(battle.units()[0].id == UnitId{"scout"});
    REQUIRE(battle.units()[1].id == UnitId{"knight"});
}

TEST_CASE("Unicode whitespace alone is not a valid character name") {
    auto scenario = crossingScenario();
    scenario.units.front().character_name = " \u00a0\u2028\u3000";
    requireRejected(makeLoader({scenario}), "Crossing", "blank character name");
}

TEST_CASE("Gym loader isolates loads") {
    // The loader stores its own copies of what it is given; this test mutates the originals after.
    std::vector<ItemId> scoutItemIds = {ItemId{"sword"}, ItemId{"potion"}};
    const UnitPlacement scout = placement(UnitId{"scout"}, "Pip", 1, 1, scoutItemIds);
    std::vector<UnitPlacement> placements = {scout};
    TerrainGrid terrain = crossingTerrain();
    GymLoader loader({BattleScenario{"Crossing", terrain, Bounds{1, 1, 3, 2}, placements}},
                     terrainPalette(), itemPalette());
    Battle first = requireLoad(loader, "Crossing");

    scoutItemIds.assign(1, ItemId{"axe"});
    terrain[1][1] = TerrainId{"lava"};
    placements.clear();

    const Unit* firstScout = requireUnitAt(first, Position{1, 1});
    requireCarries(*firstScout, {ItemId{"sword"}, ItemId{"potion"}});
    REQUIRE(requireTerrainAt(first, Position{1, 1}).id == TerrainId{"ford"});

    Battle second = requireLoad(loader, "Crossing");
    const Unit* secondScout = requireUnitAt(second, Position{1, 1});
    requireCarries(*secondScout, {ItemId{"sword"}, ItemId{"potion"}});
    REQUIRE(requireTerrainAt(second, Position{1, 1}).id == TerrainId{"ford"});
    REQUIRE(firstScout != secondScout);
    REQUIRE(&firstScout->character.inventory != &secondScout->character.inventory);
}

TEST_CASE("Gym loader maps placements") {
    Battle map = requireLoad(makeLoader({cornersScenario()}), "Corners");

    REQUIRE(map.map_bounds() == Bounds{0, 0, 5, 4});
    REQUIRE(map.board_bounds() == Bounds{1, 1, 3, 2});

    // Units stand on all four corners of the offset board.
    requireUnitAt(map, "scout", "Pip", 1, 1);
    requireUnitAt(map, "knight", "Roland", 3, 1);
    requireUnitAt(map, "archer", "Mara", 1, 2);
    requireUnitAt(map, "mage", "Ise", 3, 2);

    REQUIRE(map.unit_at(Position{2, 1}) == nullptr);
    REQUIRE(map.unit_at(Position{2, 2}) == nullptr);
    REQUIRE(!map.position_of(UnitId{"nobody"}).has_value());

    // Scenery around the board can be read but holds no unit.
    REQUIRE(requireTerrainAt(map, Position{0, 0}).id == TerrainId{"wall"});
    REQUIRE(requireTerrainAt(map, Position{4, 2}).id == TerrainId{"wall"});
    REQUIRE(map.unit_at(Position{0, 0}) == nullptr);

    // Placing a unit on that scenery is rejected by naming the unit.
    const BattleScenario ghostOnScenery =
        cornersScenario({placement(UnitId{"ghost"}, "Wisp", 0, 1)});
    requireRejected(makeLoader({ghostOnScenery}), "Corners", "ghost");
}

TEST_CASE("Gym loader rejects a duplicate unit id") {
    GymLoader loader = makeLoader({brokenScenarioWith(ScenarioDefect::DuplicateUnitId)});
    requireRejected(loader, "Broken", "scout");
}

// knight is the unit whose placement collides with the unit already on its square.
TEST_CASE("Gym loader rejects two units on one square") {
    GymLoader loader = makeLoader({brokenScenarioWith(ScenarioDefect::DuplicateSquare)});
    requireRejected(loader, "Broken", "knight");
}

TEST_CASE("Gym loader rejects a unit on scenery") {
    GymLoader loader = makeLoader({brokenScenarioWith(ScenarioDefect::UnitOnScenery)});
    requireRejected(loader, "Broken", "scout");
}

TEST_CASE("Gym loader rejects a unit east of the map") {
    GymLoader loader = makeLoader({brokenScenarioWith(ScenarioDefect::UnitEastOfMap)});
    requireRejected(loader, "Broken", "scout");
}

TEST_CASE("Gym loader rejects a unit west of the map") {
    GymLoader loader = makeLoader({brokenScenarioWith(ScenarioDefect::UnitWestOfMap)});
    requireRejected(loader, "Broken", "scout");
}

TEST_CASE("Gym loader rejects board bounds beyond the map") {
    GymLoader loader = makeLoader({brokenScenarioWith(ScenarioDefect::BoardBeyondMap)});
    requireRejected(loader, "Broken", "Broken");
}

TEST_CASE("Gym loader rejects board bounds with no area") {
    GymLoader loader = makeLoader({brokenScenarioWith(ScenarioDefect::BoardHasNoArea)});
    requireRejected(loader, "Broken", "Broken");
}

TEST_CASE("Gym loader rejects board bounds starting before the map") {
    GymLoader loader = makeLoader({brokenScenarioWith(ScenarioDefect::BoardStartsBeforeMap)});
    requireRejected(loader, "Broken", "Broken");
}

TEST_CASE("Gym loader rejects a scenario with missing terrain") {
    GymLoader loader = makeLoader({brokenScenarioWith(ScenarioDefect::MissingTerrain)});
    requireRejected(loader, "Broken", "lava");
}

TEST_CASE("Gym loader rejects a scenario with a missing item") {
    GymLoader loader = makeLoader({brokenScenarioWith(ScenarioDefect::MissingItem)});
    requireRejected(loader, "Broken", "phoenix-down");
}

TEST_CASE("Gym loader rejects an empty gym name") {
    GymLoader loader = makeLoader({namedScenario("Crossing"), namedScenario("Bridge")});
    Result<Battle> loaded = loader.load("");

    // A blank request has no name for the message to repeat.
    REQUIRE(!static_cast<bool>(loaded));
}

TEST_CASE("Gym loader rejects a gym name of spaces") {
    GymLoader loader = makeLoader({namedScenario("Crossing"), namedScenario("Bridge")});
    Result<Battle> loaded = loader.load(" ");

    // A blank request has no name for the message to repeat.
    REQUIRE(!static_cast<bool>(loaded));
}

TEST_CASE("Gym loader rejects a lowercase gym name") {
    GymLoader loader = makeLoader({namedScenario("Crossing"), namedScenario("Bridge")});
    requireRejected(loader, "crossing", "crossing");
}

TEST_CASE("Gym loader rejects an unknown gym name") {
    GymLoader loader = makeLoader({namedScenario("Crossing"), namedScenario("Bridge")});
    requireRejected(loader, "Ravine", "Ravine");
}

TEST_CASE("Gym loader rejects an ambiguous gym name") {
    GymLoader loader = makeLoader({namedScenario("Crossing"), namedScenario("Crossing")});
    requireRejected(loader, "Crossing", "Crossing");
}

TEST_CASE("Gym loader rejects a malformed terrain grid") {
    SECTION("a row shorter than the first row") {
        BattleScenario scenario{
            "Ragged", grid({{"wall", "wall"}, {"wall"}}), Bounds{0, 0, 2, 2}, {}};
        GymLoader loader({std::move(scenario)}, terrainPalette(), itemPalette());
        const std::string message = requireError(loader, "Ragged");
        REQUIRE(message.find("inconsistent terrain width at row 1") != std::string::npos);
    }
    SECTION("no rows") {
        BattleScenario scenario{"Ragged", TerrainGrid{}, Bounds{0, 0, 2, 2}, {}};
        GymLoader loader({std::move(scenario)}, terrainPalette(), itemPalette());
        const std::string message = requireError(loader, "Ragged");
        REQUIRE(message.find("empty terrain grid") != std::string::npos);
    }
    SECTION("no columns") {
        BattleScenario scenario{"Ragged", grid({{}}), Bounds{0, 0, 1, 1}, {}};
        GymLoader loader({std::move(scenario)}, terrainPalette(), itemPalette());
        const std::string message = requireError(loader, "Ragged");
        REQUIRE(message.find("empty terrain grid") != std::string::npos);
    }
    SECTION("a blank terrain cell") {
        BattleScenario scenario{"Ragged", grid({{"grass", " "}}), Bounds{0, 0, 2, 1}, {}};
        GymLoader loader({std::move(scenario)}, terrainPalette(), itemPalette());
        const std::string message = requireError(loader, "Ragged");
        REQUIRE(message.find("terrain at (1, 0) is blank") != std::string::npos);
    }
}

TEST_CASE("Gym loader rejects extreme bounds") {
    SECTION("board bounds far larger than the map") {
        BattleScenario scenario = brokenScenario();
        scenario.board_bounds =
            Bounds{1, 0, std::numeric_limits<int>::max(), std::numeric_limits<int>::max()};
        GymLoader loader({std::move(scenario)}, terrainPalette(), itemPalette());
        const std::string message = requireError(loader, "Broken");
        REQUIRE(message.find("must lie within the map bounds") != std::string::npos);
    }
    SECTION("a unit at the maximum coordinates") {
        BattleScenario scenario = brokenScenario();
        scenario.units = {placement(UnitId{"scout"}, "Pip", std::numeric_limits<int>::max(),
                                    std::numeric_limits<int>::max())};
        GymLoader loader({std::move(scenario)}, terrainPalette(), itemPalette());
        const std::string message = requireError(loader, "Broken");
        REQUIRE(message.find("scout") != std::string::npos);
        REQUIRE(message.find("outside the board bounds") != std::string::npos);
    }
    SECTION("a unit at the minimum coordinates") {
        BattleScenario scenario = brokenScenario();
        scenario.units = {placement(UnitId{"scout"}, "Pip", std::numeric_limits<int>::min(),
                                    std::numeric_limits<int>::min())};
        GymLoader loader({std::move(scenario)}, terrainPalette(), itemPalette());
        const std::string message = requireError(loader, "Broken");
        REQUIRE(message.find("scout") != std::string::npos);
        REQUIRE(message.find("outside the board bounds") != std::string::npos);
    }
}

TEST_CASE("Gym loader rejects an invalid palette") {
    SECTION("a duplicated terrain definition") {
        std::vector<TerrainDefinition> palette = terrainPalette();
        palette.push_back(TerrainDefinition{TerrainId{"grass"}});
        GymLoader loader({namedScenario("Palette")}, std::move(palette), itemPalette());
        const std::string message = requireError(loader, "Palette");
        REQUIRE(message.find("terrain definition id 'grass' is defined more than once") !=
                std::string::npos);
    }
    SECTION("a duplicated item definition") {
        std::vector<ItemDefinition> palette = itemPalette();
        palette.push_back(ItemDefinition{ItemId{"sword"}});
        GymLoader loader({namedScenario("Palette")}, terrainPalette(), std::move(palette));
        const std::string message = requireError(loader, "Palette");
        REQUIRE(message.find("item definition id 'sword' is defined more than once") !=
                std::string::npos);
    }
    SECTION("a blank terrain definition id") {
        std::vector<TerrainDefinition> palette = terrainPalette();
        palette.push_back(TerrainDefinition{TerrainId{""}});
        GymLoader loader({namedScenario("Palette")}, std::move(palette), itemPalette());
        const std::string message = requireError(loader, "Palette");
        REQUIRE(message.find("a terrain definition has a blank id") != std::string::npos);
    }
    SECTION("a blank item definition id") {
        std::vector<ItemDefinition> palette = itemPalette();
        palette.push_back(ItemDefinition{ItemId{""}});
        GymLoader loader({namedScenario("Palette")}, terrainPalette(), std::move(palette));
        const std::string message = requireError(loader, "Palette");
        REQUIRE(message.find("item definition has a blank id") != std::string::npos);
    }
}

TEST_CASE("Gym loader rejects out-of-map squares") {
    SECTION("a unit north of the map") {
        BattleScenario scenario = brokenScenario();
        scenario.units = {placement(UnitId{"scout"}, "Pip", 1, -1)};
        GymLoader loader({std::move(scenario)}, terrainPalette(), itemPalette());
        const std::string message = requireError(loader, "Broken");
        REQUIRE(message.find("scout") != std::string::npos);
        REQUIRE(message.find("outside the board bounds") != std::string::npos);
    }
    SECTION("a unit south of the map") {
        BattleScenario scenario = brokenScenario();
        scenario.units = {placement(UnitId{"scout"}, "Pip", 1, 3)};
        GymLoader loader({std::move(scenario)}, terrainPalette(), itemPalette());
        const std::string message = requireError(loader, "Broken");
        REQUIRE(message.find("scout") != std::string::npos);
        REQUIRE(message.find("outside the board bounds") != std::string::npos);
    }
    SECTION("reading terrain outside the map") {
        const Battle broken = requireLoad(makeLoader({brokenScenario()}), "Broken");
        const Result<TerrainDefinition> east = broken.terrain_at(Position{4, 0});
        REQUIRE(!static_cast<bool>(east));
        REQUIRE(east.error().message.find("outside the map bounds") != std::string::npos);
        const Result<TerrainDefinition> south = broken.terrain_at(Position{0, 3});
        REQUIRE(!static_cast<bool>(south));
        REQUIRE(south.error().message.find("outside the map bounds") != std::string::npos);
    }
}

TEST_CASE("Gym loader produces independent repeated loads") {
    GymLoader loader = makeLoader({crossingScenario(), bridgeScenario()});

    const Battle firstCrossing = requireLoad(loader, "Crossing");
    const Battle bridge = requireLoad(loader, "Bridge");
    const Battle secondCrossing = requireLoad(loader, "Crossing");
    const Battle secondBridge = requireLoad(loader, "Bridge");

    REQUIRE(firstCrossing == secondCrossing);
    REQUIRE(bridge == secondBridge);
    REQUIRE(firstCrossing != bridge);

    const Unit* firstScout = requireUnitAt(firstCrossing, Position{1, 1});
    const Unit* secondScout = requireUnitAt(secondCrossing, Position{1, 1});
    REQUIRE(firstScout != secondScout);
    REQUIRE(*firstScout == *secondScout);
    REQUIRE(&firstScout->character.inventory != &secondScout->character.inventory);
}
