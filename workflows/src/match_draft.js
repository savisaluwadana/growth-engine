// If a past run created the draft but stopped before saving its ID, use that draft instead of making a second one.
const job = $('Caption ready').first().json;
const decode = { '&amp;': '&', '&lt;': '<', '&gt;': '>', '&quot;': '"', '&#39;': "'", '&nbsp;': ' ' };
const words = (s) => (s || '').replace(/<[^>]*>/g, ' ').replace(/&(amp|lt|gt|quot|#39|nbsp);/g, (m) => decode[m]).replace(/\s+/g, ' ').trim();
const answer = $input.first().json;
if (!Array.isArray(answer.posts)) throw new Error('Postiz sent an unexpected answer when listing posts.');
const wanted = words(job.draft.posts[0].value[0].content);
const match = answer.posts.find((p) => p.integration?.id === job.postiz_channel_id && words(p.content) === wanted);
return [{ json: { ...job, postiz_id: match?.id || '' } }];
