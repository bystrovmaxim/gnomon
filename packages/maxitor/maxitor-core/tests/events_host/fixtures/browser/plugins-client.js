// The browser fixture substitutes the Next server-action boundary only.
const call = async (name, data) => (await fetch("/fixture/" + name, {
  method: "POST", body: JSON.stringify(data), headers: {"content-type": "application/json"},
})).json();

export const eventStatus = code => call("status", {code});
export const operatorStatus = () => call("operator");
export const skipDelivery = data => call("skip", data);
export const grantJournal = data => call("grant", data);
export const revokeJournal = data => call("revoke", data);
