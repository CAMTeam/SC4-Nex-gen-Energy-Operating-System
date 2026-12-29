// NEON DLL - values of the queried building in the query windows (see NeonQuery.cpp).
#pragma once
class NeonGridModel;

namespace NeonQuery
{
	// When a city opens and when it closes. The model must live as long as the city.
	void Register(const NeonGridModel* model);
	void Unregister();
}
