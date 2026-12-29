const job = $('Caption ready').first().json;
const answer = $input.first().json;
const id = answer.postiz_id || answer.postId;
if (!id) throw new Error('Postiz did not return a post ID.');
return [{ json: { row_id: job.row_id, postiz_id: id, drafted_at: new Date().toISOString() } }];
