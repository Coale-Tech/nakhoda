import { call } from "frappe-ui";
import { ref } from "vue";

/** One copy of `nakhoda.api.agents.list_agents` for the AI Model and Agents tabs. */
const data = ref({ model: null, agents: [], models: [] });
const loading = ref(false);
const error = ref(false);

async function load() {
	loading.value = true;
	error.value = false;
	try {
		data.value = await call("nakhoda.api.agents.list_agents");
	} catch {
		error.value = true;
	} finally {
		loading.value = false;
	}
}

export function useAgents() {
	return {
		data,
		loading,
		error,
		load,
		async setModel(model) {
			await call("nakhoda.api.agents.set_model", { model });
			await load();
		},
		async update(dashboardType, changes) {
			await call("nakhoda.api.agents.update_agent", { dashboard_type: dashboardType, ...changes });
			await load();
		},
	};
}
