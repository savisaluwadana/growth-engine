// Postiz said no (4xx): retrying will not help, so tell the person.
// Postiz was down or busy: stop here, and the next run tries again.
const job = $('Caption ready').first().json;
const error = $input.first().json.error || {};
const status = Number(error.status || error.httpCode || error.statusCode || String(error.message || '').match(/\b(4\d\d|5\d\d)\b/)?.[1] || 0);
if (status < 400 || status >= 500 || [401, 408, 429].includes(status)) {
  throw new Error(`Postiz is not available right now (${status || error.message || 'no answer'}). The next run will try again.`);
}
return [{ json: { ok: false, brief_id: job.brief_id, reason: `${job.platform}: Postiz refused the draft. ${String(error.message || status).slice(0, 300)}` } }];
