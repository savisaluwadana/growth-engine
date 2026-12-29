// A caption that breaks a rule is never saved or sent. A person has to look at it.
const job = $('Row ready').first().json;
const trouble = $input.first().json.problem; // the hub says what is wrong with the AI key, the credit or the model
let caption = $input.first().json.choices?.[0]?.message?.content;
caption = typeof caption === 'string' ? caption.trim().replace(/\s*—\s*/g, ', ') : '';
const plain = (s) => s.toLowerCase().normalize('NFKC').replace(/[^\p{L}\p{N}%]+/gu, ' ').trim();
const contains = (phrase) => ` ${plain(caption)} `.includes(` ${plain(phrase)} `);

const problems = [];
if (trouble) problems.push(trouble);
else if (!caption) problems.push('The AI returned no text.');
if ([...caption].length > job.max_length) problems.push(`The caption is ${[...caption].length} characters. The limit is ${job.max_length}.`);
for (const phrase of job.brand.banned) if (plain(phrase) && contains(phrase)) problems.push(`It uses the banned claim "${phrase}".`);
for (const name of job.other_brands) if (plain(name) && contains(name)) problems.push(`It mentions another brand: ${name}.`);

return [{ json: problems.length
  ? { ok: false, brief_id: job.brief_id, reason: `${job.platform}: ${problems.join(' ')}` }
  : { ok: true, row_id: job.row_id, caption } }];
