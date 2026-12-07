import { call, toast } from "frappe-ui";

/**
 * The one chat is Flow's panel (`window.flow`, from Flow's launcher script). `openChat` opens it
 * on `agent` in a chat of its own, kept per agent in the browser so a second click returns to it;
 * the panel's agent picker offers the rest.
 */
export async function openChat(agent) {
	if (!window.flow) return toast.error("Flow's chat is not available for your account");
	const key = `nakhoda:chat:${agent}`;
	let session = localStorage.getItem(key);
	try {
		// Gone since last time (deleted, or another user's browser profile): start a new one.
		if (session) await call("frappe.flow.api.session", { session });
	} catch {
		session = null;
	}
	try {
		if (!session) {
			session = (await call("frappe.flow.api.create_session", { agent })).name;
			localStorage.setItem(key, session);
		}
		window.flow.open({ session });
	} catch (e) {
		toast.error(e?.message || "Could not start the chat");
	}
}
