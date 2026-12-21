#pragma once
#include <compare>
#include <map>
#include <optional>
#include <string>
#include <utility>
#include <variant>
#include <vector>

namespace Anaeon {
template <class Tag> struct Id {
    std::string value;
    auto operator<=>(const Id&) const = default;
};
using UnitId = Id<struct UnitTag>;
using TerrainId = Id<struct TerrainTag>;
using ItemId = Id<struct ItemTag>;
struct Position {
    int x, y;
    auto operator<=>(const Position&) const = default;
};
struct Bounds {
    int x, y, width, height;
    bool contains(Position p) const;
    bool operator==(const Bounds&) const = default;
};
struct TerrainDefinition {
    TerrainId id;
    bool operator==(const TerrainDefinition&) const = default;
};
struct ItemDefinition {
    ItemId id;
    bool operator==(const ItemDefinition&) const = default;
};
struct UnitPlacement {
    UnitId id;
    std::string character_name;
    Position position;
    std::vector<ItemId> item_ids;
};
struct BattleScenario {
    std::string name;
    std::vector<std::vector<TerrainId>> terrain;
    Bounds board_bounds;
    std::vector<UnitPlacement> units;
};
struct Character {
    std::string name;
    std::vector<ItemDefinition> inventory;
    bool operator==(const Character&) const = default;
};
struct Unit {
    UnitId id;
    Character character;
    bool operator==(const Unit&) const = default;
};
struct Error {
    std::string message;
};
template <class T, class E = Error> struct [[nodiscard]] Result {
    std::variant<T, E> data;
    explicit operator bool() const { return std::holds_alternative<T>(data); }
    const T& value() const& { return std::get<T>(data); }
    T value() && { return std::get<T>(std::move(data)); }
    const E& error() const& { return std::get<E>(data); }
    E error() && { return std::get<E>(std::move(data)); }
};
class Battle {
  public:
    static Result<Battle> create(const BattleScenario&, const std::vector<TerrainDefinition>&,
                                 const std::vector<ItemDefinition>&);
    const std::string& name() const { return name_; }
    Bounds map_bounds() const { return map_; }
    Bounds board_bounds() const { return board_; }
    Result<TerrainDefinition> terrain_at(Position) const;
    const Unit* unit_at(Position) const&;
    const Unit* unit_at(Position) const&& = delete;
    std::optional<Position> position_of(const UnitId&) const;
    const std::vector<Unit>& units() const { return units_; }
    bool operator==(const Battle&) const = default;

  private:
    Battle() = default;
    std::string name_;
    Bounds map_{}, board_{};
    std::vector<std::vector<TerrainDefinition>> terrain_;
    std::vector<Unit> units_;
    std::map<Position, std::size_t> occupants_;
    std::map<UnitId, Position> positions_;
};
class GymLoader {
  public:
    GymLoader(std::vector<BattleScenario>, std::vector<TerrainDefinition>,
              std::vector<ItemDefinition>);
    Result<Battle> load(const std::string& name) const;

  private:
    std::vector<BattleScenario> scenarios_;
    std::vector<TerrainDefinition> terrain_;
    std::vector<ItemDefinition> items_;
};
} // namespace Anaeon
