// Host-side checks of the special plants, the battery stacks and the values of the queried plant in the grid model. Exits with 1 on any failure.
#include "../src/NeonGridModel.h"
#include "../src/NeonIds.h"
#include "../src/NeonQueryTokens.h"
#include "../src/NeonRules.h"
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <iterator>
#include <string>
#include <vector>
using namespace NeonIds;

namespace
{
	int failures = 0;

	void Check(const std::string& what, double value, double expected)
	{
		const bool ok = value == expected;
		std::printf("%s  %s: %g%s\n", ok ? "ok  " : "FAIL", what.c_str(), value, ok ? "" : (" instead of " + std::to_string(expected)).c_str());
		if (!ok) ++failures;
	}

	struct City
	{
		NeonGridModel model;
		uintptr_t nextKey = 1;

		uintptr_t Add(std::vector<uint32_t> groups, double mwh)
		{
			NeonRules::ExemplarFacts facts;
			facts.groups = std::move(groups);
			facts.powerProduced = mwh;
			facts.mwh = mwh;
			model.AddBuilding(nextKey, NeonRules::MakeRecord(facts));
			return nextKey++;
		}

		void Update(double produced)
		{
			NeonGridInputs inputs;
			inputs.powerProduced = produced;
			model.Update(inputs);
		}

		double operator[](const char* name) const
		{
			double value = -1;
			model.TryGetValue(name, value);
			return value;
		}
	};

	void TestSpecialPlants()
	{
		struct Case { const char* letter; uint32_t loadClass; const char* largeCount; const char* smallCount; };
		for (const Case& c : { Case{ "I", kOgIntermediate, "LARGE_INTERM_COUNT", "SMALL_INTERM_COUNT" },
			Case{ "B", kOgBaseLoad, "LARGE_BASE_COUNT", "SMALL_BASE_COUNT" }, Case{ "P", kOgPeak, "LARGE_PEAK_COUNT", "SMALL_PEAK_COUNT" } })
		{
			City city;
			city.Add({ 0x1004, 0x1400, kOgSpecial, c.loadClass }, 20000);
			city.Add({ 0x1004, 0x1400, kOgSpecial, c.loadClass }, 1000);
			city.Update(21000);
			const std::string x = c.letter;
			const auto value = [&](const std::string& name) { return city[name.c_str()]; };
			Check("special " + x + " large count", value("LARGE_SPECIAL_" + x + "_COUNT"), 1);
			Check("special " + x + " small count", value("SMALL_SPECIAL_" + x + "_COUNT"), 1);
			Check("special " + x + " large kVA", value("LARGE_SPECIAL_" + x + "_RATING"), 50000);
			Check("special " + x + " small kVA", value("SMALL_SPECIAL_" + x + "_RATING"), 2500);
			Check("special " + x + " large MWh", value("L_SPECIAL_" + x + "_POWER"), 20000);
			Check("special " + x + " small MWh", value("S_SPECIAL_" + x + "_POWER"), 1000);
			Check("special " + x + " MWh", value("D_SPECIAL_" + x + "_POWER"), 21000);
			Check("special " + x + " in the large plants of the class", value("LARGE_" + x + "_POWER"), 20000);
			Check("special " + x + " in the small plants of the class", value("SMALL_" + x + "_POWER"), 1000);
			Check("special " + x + " in the class count", value(c.largeCount) + value(c.smallCount), 2);
			Check("special " + x + " generation of the class", value("GEN_" + x + "_POWER"), 21000);
			Check("special " + x + " load on the transmission stations", value("LARGE_PLANTS_RATING"), 50000);
			Check("special " + x + " load on the distribution substations", value("SMALL_PLANTS_RATING"), 2500);
			Check("special " + x + " in the total", value("TOTAL_POWER_COUNT"), 2);
			for (const char* other : { "I", "B", "P" })
			{
				if (x != other) Check("special " + x + " not in " + other, value(std::string("LARGE_SPECIAL_") + other + "_COUNT"), 0);
			}
		}

		City city;
		const uintptr_t demolished = city.Add({ kOgSpecial, kOgBaseLoad }, 20000);
		city.Add({ kOgSpecial }, 20000);
		city.Add({ kOgSpecial, kOgCoal, kOgBaseLoad }, 20000);
		city.model.RemoveBuilding(demolished);
		city.Update(0);
		Check("demolished, without class or with a fuel: not special", city["LARGE_SPECIAL_B_COUNT"], 0);
		Check("a special plant with a fuel group counts as that fuel", city["LARGE_COAL_COUNT"], 1);

		City mixed;
		mixed.Add({ kOgSpecial, kOgTidal, kOgIntermediate }, 20000);
		mixed.Add({ kOgSpecial, 0xBB3500C0, kOgBaseLoad }, 20000);
		mixed.Update(0);
		Check("special and tidal counts as tidal", mixed["LARGE_TIDAL_COUNT"], 1);
		Check("special and tidal is not special", mixed["LARGE_SPECIAL_I_COUNT"], 0);
		Check("special with a legacy coal group counts as coal", mixed["LARGE_COAL_COUNT"], 1);
		Check("special with a legacy coal group is not special", mixed["LARGE_SPECIAL_B_COUNT"], 0);

		City threshold;
		threshold.Add({ kOgSpecial, kOgBaseLoad }, 7999);
		threshold.Add({ kOgSpecial, kOgBaseLoad }, 8000);
		threshold.Update(0);
		Check("7,999 MWh is a small plant", threshold["S_SPECIAL_B_POWER"], 7999);
		Check("8,000 MWh is a large plant", threshold["L_SPECIAL_B_POWER"], 8000);
	}

	void TestSpecialRules()
	{
		const NeonRules::ExemplarFacts battersea{ { 0x1004, 0x1400, kOgSpecial, kOgBaseLoad }, 20000.0, std::nullopt, std::nullopt, std::nullopt };
		NeonRules::Fill fill;
		Check("special plant without problems", static_cast<double>(NeonRules::CheckGeneratingPlant(battersea, fill).size()), 0);
		Check("special plant is a generating plant", NeonRules::IsGeneratingPlant(battersea.groups), 1);
		Check("special plant kVA filled in", fill.kva.value_or(0), 50000);
		Check("special group is a NEON group", NeonRules::IsNeonGroup(kOgSpecial), 1);
	}

	void TestBatteryStacks()
	{
		City city;
		const uintptr_t removed = city.Add({ kOgPowerStorage }, 300);
		city.Add({ kOgPowerStorage }, 150);
		city.Update(0);
		Check("stacks from the capacity (300 and 150 MWh)", city["BATTERY_COUNT"], 160 + 80);
		Check("battery lots", city["BATTERY_LOT_COUNT"], 2);
		Check("battery capacity", city["BATTERY_P_POWER"], 450);
		city.model.RemoveBuilding(removed);
		city.Update(0);
		Check("stacks after a demolition", city["BATTERY_COUNT"], 80);

		struct Lot { double mwh, stacks; };
		for (const Lot& lot : { Lot{ 15, 8 }, Lot{ 30, 16 }, Lot{ 76, 40 }, Lot{ 300, 160 }, Lot{ 0, 0 } })
		{
			City single;
			single.Add({ kOgPowerStorage }, lot.mwh);
			single.Update(0);
			Check("stacks of a battery of " + std::to_string(static_cast<int>(lot.mwh)) + " MWh", single["BATTERY_COUNT"], lot.stacks);
		}

		City tesla; // the four SM2 lots keep the stacks of their legacy group, whatever their capacity
		for (uint32_t group : { 0xBB350040u, 0xBB350041u, 0xBB350042u, 0xBB350043u }) tesla.Add({ kOgPowerStorage, group }, 1000);
		tesla.Update(0);
		Check("stacks of the four SM2 Tesla lots", tesla["BATTERY_COUNT"], 8 + 16 + 40 + 160);
	}

	// The two values of the query window of a plant: the formulas of the former texts of NEON, one pair for each plant,
	//   output: math.floor(mwh_rating * (1 + DEV_x_POWER / math.max(SUP_GEN_x_POWER, 1)))
	//   used:   the same, multiplied by x_PERCENT before rounding down
	// with x = the load class of the plant.
	void TestQueriedPlant()
	{
		struct Case { const char* letter; uint32_t loadClass, fuel; double mwh; };
		const Case cases[] = { { "I", kOgIntermediate, kOgWind, 1800 }, { "B", kOgBaseLoad, kOgCoal, 7500 },
			{ "B", kOgBaseLoad, kOgFusion, 40000 }, { "P", kOgPeak, kOgOil, 6100 } };
		City city;
		std::vector<uintptr_t> keys;
		for (const Case& c : cases) keys.push_back(city.Add({ 0x1004, 0x1400, c.fuel, c.loadClass }, c.mwh));
		NeonGridInputs inputs;
		inputs.powerDemanded = inputs.powerConsumed = 30000;
		inputs.powerProduced = 50000; // less than the 55,400 MWh of the plants: they are old, so each one delivers less
		city.model.Update(inputs);

		for (size_t i = 0; i < std::size(cases); ++i)
		{
			const Case& c = cases[i];
			const std::string x = c.letter;
			const double factor = 1 + city[("DEV_" + x + "_POWER").c_str()] / std::max(city[("SUP_GEN_" + x + "_POWER").c_str()], 1.0);
			NeonGridModel::PlantPower power;
			Check("queried plant found", city.model.QueriedPlant(keys[i], power), 1);
			Check("output of a plant of " + std::to_string(static_cast<int>(c.mwh)) + " MWh", power.output, std::floor(c.mwh * factor));
			Check("used by the city", power.used, std::floor(c.mwh * city[(x + "_PERCENT").c_str()] * factor));
			Check("an old plant gives less than its rating", power.output < c.mwh, 1);
		}
		NeonGridModel::PlantPower none;
		Check("not a NEON building", city.model.QueriedPlant(9999, none), 0);

		City waste; // half of the garbage that two equal plants can burn: each one gives half of its rating
		const uintptr_t first = waste.Add({ kOgWasteToEnergy, kOgBaseLoad }, 1000);
		waste.Add({ kOgWasteToEnergy, kOgBaseLoad }, 1000);
		NeonGridInputs burned;
		burned.garbageToEnergy = 10000;
		burned.powerProduced = 1000;
		waste.model.Update(burned);
		NeonGridModel::PlantPower half;
		waste.model.QueriedPlant(first, half);
		Check("waste to energy follows the garbage burned", half.output, 500);

		City unclassed;
		const uintptr_t plain = unclassed.Add({ kOgSpecial }, 1200);
		unclassed.Update(1200);
		NeonGridModel::PlantPower rating;
		unclassed.model.QueriedPlant(plain, rating);
		Check("without a load class: the rating", rating.output, 1200);
		Check("without a load class: nothing used", rating.used, 0);
	}

	void TestQueryTokens()
	{
		using namespace NeonQueryTokens;
		const NeonGridModel::PlantPower power{ 7123, 6010 };
		Check("token of the output", *PlantValue("neon_plant_output", power) == "7123", 1);
		Check("token of the power used", *PlantValue("neon_plant_used", power) == "6010", 1);
		Check("a token of the game is left alone", PlantValue("city", power).has_value(), 0);
		// The notes of the former windows, one for each type of plant: label and value.
		struct NoteCase { const char* name; std::vector<uint32_t> groups; uint32_t label, value; };
		const NoteCase notes[] = {
			{ "coal",                           { 0x1004, kOgCoal, kOgBaseLoad },   0x10000083, 0x20000083 },
			{ "oil",                            { kOgOil },                         0x10000087, 0x20000087 },
			{ "gas",                            { kOgNaturalGas },                  0x10000087, 0x20000087 },
			{ "a gas generator is no gas plant", { kOgGenerators, kOgNaturalGas },  0x1000007E, 0x2000007E },
			{ "solar plant",                    { kOgSolar },                       0x10000081, 0x20000081 },
			{ "solar panels",                   { kOgGenerators, kOgSolar },        0x10000081, 0x20000081 },
			{ "wind",                           { kOgWind },                        0x10000082, 0x20000082 },
			{ "geothermal",                     { kOgGeothermal },                  0x10000085, 0x20000085 },
			{ "fission",                        { kOgFission },                     0x10000086, 0x20000086 },
			{ "fusion",                         { kOgFusion },                      0x10000088, 0x20000088 },
			{ "waste to energy",                { kOgWasteToEnergy },               0x10000084, 0x20000084 },
			{ "special: the general note",      { kOgSpecial },                     0x10000083, 0x20000083 },
		};
		for (const NoteCase& c : notes)
		{
			Check(c.name, NoteOf(c.groups).label, c.label);
			Check(c.name, NoteOf(c.groups).value, c.value);
		}
	}
}

int main()
{
	TestSpecialPlants();
	TestSpecialRules();
	TestBatteryStacks();
	TestQueriedPlant();
	TestQueryTokens();
	std::printf("failures: %d\n", failures);
	return failures == 0 ? 0 : 1;
}
