// The content row for this job, whether it was found or just created.
const job = $('One at a time').first().json;
const row = $input.first().json.results ? $input.first().json.results[0] : $input.first().json;
return [{ json: { ...job, row_id: row.id, caption: row.Caption || '' } }];
