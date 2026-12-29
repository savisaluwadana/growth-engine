const results = $input.all().map((item) => item.json);
const ids = [...new Set(results.map((r) => r.brief_id))];
return ids
  .filter((id) => {
    const mine = results.filter((r) => r.brief_id === id);
    return mine.every((r) => r.done) && mine.length === mine[0].jobs_in_brief;
  })
  .map((id) => ({ json: { brief_id: id } }));
