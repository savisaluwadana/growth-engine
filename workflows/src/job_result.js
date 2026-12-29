const job = $('One at a time').first().json;
const input = $input.first().json;
// Only a saved content row, or one that was already drafted, counts as done.
const row = input.results ? input.results[0] : input;
return [{ json: { brief_id: job.brief_id, jobs_in_brief: job.jobs_in_brief, done: Boolean(row?.['Postiz post ID']) } }];
