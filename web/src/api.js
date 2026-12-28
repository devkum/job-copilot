// The only file that talks to the Python server. Every answer is plain data (JSON).

async function request(address, options) {
  let reply;
  try {
    reply = await fetch("/api" + address, options);
  } catch {
    throw new Error("Job Copilot isn't running. Start it again, then reload this page.");
  }
  const answer = await reply.json().catch(() => null);
  if (!reply.ok) throw new Error(answer?.problem || "Something went wrong. Try again.");
  return answer;
}

// "Show me something"
export const get = (address) => request(address);

// "Do something". body is an object, or a FormData when there is a file in it.
export function send(address, body = {}) {
  if (body instanceof FormData) return request(address, { method: "POST", body });
  return request(address, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}
