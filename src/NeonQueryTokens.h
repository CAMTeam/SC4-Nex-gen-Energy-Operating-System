// NEON DLL - the tokens of the query windows, without any game code, so they can be tested without the game
// (tests/grid_model_test.cpp). Used by NeonQuery.cpp, which explains them.
#pragma once
#include "NeonGridModel.h"
#include "NeonIds.h"
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

namespace NeonQueryTokens
{
	// As written in the texts, without the two '#'.
	inline constexpr std::string_view kPlantOutput    = "neon_plant_output";     // MWh the plant can deliver now
	inline constexpr std::string_view kPlantUsed      = "neon_plant_used";       // MWh of them that the city uses
	inline constexpr std::string_view kPlantNote      = "neon_plant_note";       // "Fuel Spills Cleaned Up", by type of plant
	inline constexpr std::string_view kPlantNoteValue = "neon_plant_note_value"; // its number

	// The last line of the window of a plant: two LTEXT instances of the group 0xBB352500 (NEON_UI_Office and the UI
	// packages of the sources in NEON/), its name and its value.
	struct Note { uint32_t label, value; };

	inline Note NoteOf(const std::vector<uint32_t>& groups)
	{
		using namespace NeonIds;
		const auto has = [&](uint32_t og) { return std::find(groups.begin(), groups.end(), og) != groups.end(); };
		constexpr Note accidents = { 0x10000083, 0x20000083 }; // Days Since Last Accident

		struct FuelNote { uint32_t fuel; Note note; };
		static constexpr FuelNote notes[] = {
			{ kOgSolar,         { 0x10000081, 0x20000081 } }, // Stuck Mirror Motors; before the generators: also for the solar ones
			{ kOgGenerators,    { 0x1000007E, 0x2000007E } }, // Late Fuel Deliveries Per Month
			{ kOgCoal,          accidents },
			{ kOgOil,           { 0x10000087, 0x20000087 } }, // Fuel Spills Cleaned Up
			{ kOgNaturalGas,    { 0x10000087, 0x20000087 } },
			{ kOgWind,          { 0x10000082, 0x20000082 } }, // Bird Carcasses Removed Today
			{ kOgGeothermal,    { 0x10000085, 0x20000085 } }, // Sulfur Smell Complaints
			{ kOgFission,       { 0x10000086, 0x20000086 } }, // Barrels of Waste Misplaced
			{ kOgFusion,        { 0x10000088, 0x20000088 } }, // CTD's Logged by IT
			{ kOgWasteToEnergy, { 0x10000084, 0x20000084 } }, // Body Parts Discovered
		};
		for (const FuelNote& n : notes)
		{
			if (has(n.fuel)) return n.note;
		}
		return accidents;
	}

	// The text of a number token, or empty if the token is not one of them. Whole numbers without separators, as
	// math.floor gives them in the other texts of the windows.
	inline std::optional<std::string> PlantValue(std::string_view token, const NeonGridModel::PlantPower& power)
	{
		double value;
		if (token == kPlantOutput) value = power.output;
		else if (token == kPlantUsed) value = power.used;
		else return std::nullopt;
		char text[32];
		std::snprintf(text, sizeof(text), "%.0f", value);
		return std::string(text);
	}
}
