////////////////////////////////////////////////////////////////////////////
//
// NEON DLL: values of the queried building in the query windows.
//
// The Lua of the game does not know which building was clicked, so a text can only show a value of one plant if it names
// the occupant group of that plant. NEON therefore had one window and two texts for every power plant. This module adds
// tokens for the texts of a building query window, so one window can serve every plant of a load class:
//
//   #neon_plant_output#      MWh the plant can deliver now: its MWh Rating, corrected for the real production of the city
//   #neon_plant_used#        how many of them the city uses: the same share for all the plants of a load class
//   #neon_plant_note#        name of the last line, by type of plant ("Fuel Spills Cleaned Up")
//   #neon_plant_note_value#  value of the last line
//
// The two numbers are the formulas of the former texts (NeonGridModel::QueriedPlant); the note is an LTEXT of NEON,
// read in the language of the game.
//
// How it works: sc4-query-ui-hooks tells its subscribers when a building query opens and closes. Before the window is
// built a callback for unknown tokens is added to the game's string detokenizer; after the window is shown it is removed.
// The company names of the windows work in the same way, in SC4SIM (src/query/CompanyNames.cpp). The numbers are computed
// when the token is read, not when the window opens: the text "Serviced by", which comes before them in every NEON
// window, recalculates the grid.
// No game code is patched and no address is used.
//
// Without SC4QueryUIHooks.dll the windows show the names of the tokens instead of these values.
//
// Confidence: probable. The interfaces are those of gzcom-dll that sc4-query-ui-hooks uses for its own tokens; not yet
// tested in the game.
//
////////////////////////////////////////////////////////////////////////////

#include "NeonQuery.h"
#include "NeonGridModel.h"
#include "NeonLog.h"
#include "NeonQueryTokens.h"

#include "cIBuildingQueryDialogHookTarget.h"
#include "cIBuildingQueryHookServer.h"

#include "cIGZCOM.h"
#include "cIGZString.h"
#include "cISC4App.h"
#include "cISC4Occupant.h"
#include "cISCStringDetokenizer.h"
#include "cRZAutoRefCount.h"
#include "cRZBaseString.h"
#include "GZServPtrs.h"
#include "StringResourceKey.h"
#include "StringResourceManager.h"

#include <optional>
#include <string>
#include <string_view>

namespace
{
	constexpr uint32_t kNoteTextGroup = 0xBB352500; // LTEXT group of the labels and values of the NEON windows

	cISCStringDetokenizer* Detokenizer()
	{
		cISC4AppPtr app;
		return app ? app->GetStringDetokenizer() : nullptr;
	}

	// The text of an LTEXT with its own tokens resolved (the value of a note is a Lua function). Empty if it is missing.
	std::string LoadText(cISCStringDetokenizer& detokenizer, uint32_t instance)
	{
		cRZAutoRefCount<cIGZString> text;
		if (!StringResourceManager::GetLocalizedString(StringResourceKey(kNoteTextGroup, instance), text))
		{
			NeonLog::Write(NeonLog::Level::Warning, "Query: text 0x%08X 0x%08X not found.", kNoteTextGroup, instance);
			return {};
		}
		cRZBaseString result;
		detokenizer.Detokenize(*text, result);
		return result.ToChar();
	}

	class QueryTarget final : public cIBuildingQueryDialogHookTarget
	{
	public:
		bool QueryInterface(uint32_t riid, void** ppvObj) override
		{
			if (riid == GZIID_cIBuildingQueryHookTarget || riid == GZIID_cIGZUnknown)
			{
				*ppvObj = static_cast<cIBuildingQueryDialogHookTarget*>(this);
				AddRef();
				return true;
			}
			return false;
		}
		uint32_t AddRef() override { return ++refCount; }
		uint32_t Release() override { return refCount > 0 ? --refCount : 0; }

		void BeforeDialogShown(cISC4Occupant* occupant) override
		{
			cISCStringDetokenizer* const detokenizer = Detokenizer();
			if (!detokenizer) return;
			building = reinterpret_cast<uintptr_t>(occupant);
			noteLabel.clear();
			noteValue.clear();
			if (const NeonBuildingRecord* const record = model ? model->FindBuilding(building) : nullptr)
			{
				const NeonQueryTokens::Note note = NeonQueryTokens::NoteOf(record->groups);
				noteLabel = LoadText(*detokenizer, note.label);
				noteValue = LoadText(*detokenizer, note.value);
			}
			detokenizer->AddUnknownTokenReplacementMethod(&ReplaceToken, this, true);
		}

		void AfterDialogShown(cISC4Occupant*) override
		{
			if (cISCStringDetokenizer* const detokenizer = Detokenizer())
			{
				detokenizer->AddUnknownTokenReplacementMethod(&ReplaceToken, this, false);
			}
		}

		const NeonGridModel* model = nullptr;

	private:
		// The game calls it for a token that it does not know. True: the token is ours and `value` is its text.
		static bool ReplaceToken(cIGZString const& token, cIGZString& value, void* context)
		{
			const auto* const self = static_cast<const QueryTarget*>(context);
			const std::string_view name(token.Data(), token.Strlen());
			if (name == NeonQueryTokens::kPlantNote) value.FromChar(self->noteLabel.c_str());
			else if (name == NeonQueryTokens::kPlantNoteValue) value.FromChar(self->noteValue.c_str());
			else
			{
				NeonGridModel::PlantPower power; // 0 for a building that NEON does not count
				if (self->model) self->model->QueriedPlant(self->building, power);
				const std::optional<std::string> text = NeonQueryTokens::PlantValue(name, power);
				if (!text) return false;
				value.FromChar(text->c_str());
			}
			return true;
		}

		uint32_t refCount = 0;
		uintptr_t building = 0;
		std::string noteLabel, noteValue;
	};

	QueryTarget queryTarget; // the callback's context: valid as long as the DLL
	bool registered = false;

	bool GetHookServer(cRZAutoRefCount<cIBuildingQueryHookServer>& server)
	{
		cIGZCOM* const com = GZCOM();
		return com && com->GetClassObject(GZCLSID_cIBuildingQueryHookServer, GZIID_cIBuildingQueryHookServer, server.AsPPVoid());
	}
}

void NeonQuery::Register(const NeonGridModel* model)
{
	queryTarget.model = model;
	if (registered) return;
	cRZAutoRefCount<cIBuildingQueryHookServer> server;
	registered = GetHookServer(server) && server->AddNotification(&queryTarget);
	if (registered) NeonLog::Write(NeonLog::Level::Info, "Query: values of the queried plant available in the query windows.");
	else NeonLog::Write(NeonLog::Level::Warning,
		"SC4QueryUIHooks.dll not found: the query windows of the power plants show no values of the single plant.");
}

void NeonQuery::Unregister()
{
	queryTarget.model = nullptr;
	if (!registered) return;
	cRZAutoRefCount<cIBuildingQueryHookServer> server;
	if (GetHookServer(server)) server->RemoveNotification(&queryTarget);
	registered = false;
}
