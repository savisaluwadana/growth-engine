// Turns approved briefs into one job per channel, and blocks anything that could mix brands.
const briefs = $('Get approved briefs').first().json.results;
const brandPage = $('Get brands').first().json;
const channelPage = $('Get channels').first().json;
if (brandPage.next || channelPage.next) throw new Error('More than 200 brands or channels is not supported yet.');
const brands = brandPage.results;
const channels = channelPage.results;
const postiz = $('Get Postiz channels').all().map((item) => item.json).filter((c) => c.id);

const lines = (text) => (text || '').split('\n').map((s) => s.trim()).filter(Boolean);
const VIDEO_ONLY = ['youtube', 'tiktok'];
const output = [];

for (const brief of briefs) {
  const stop = (reason) => output.push({ json: { ok: false, brief_id: brief.id, reason } });
  const format = brief.Format?.value || 'text';
  // The hub makes pictures and videos first. "clips" briefs are handled by the hub alone.
  if (format === 'clips' || (format !== 'text' && brief['Media status']?.value !== 'ready')) continue;

  if (brief.Brand.length !== 1) { stop('Choose exactly one brand.'); continue; }
  const brand = brands.find((b) => b.id === brief.Brand[0].id);
  if (!brand || !brand.Active) { stop('This brand is switched off. Check its brand file.'); continue; }
  if (!(brief.Angle || '').trim()) { stop('Fill in the angle: what should this post say?'); continue; }

  // "app" means Claude Code, Codex or another connected app writes the words. The hub tells the person when it waits for that.
  if (brand.Writer === 'app' && !brief['Words ready']) continue;
  if (!brief['Words ready'] && !__LLM_MODEL__) { stop('No AI model is set. Add its key, or let your AI app write for this workspace.'); continue; }

  let media = [];
  if (format !== 'text') {
    try { media = JSON.parse(brief.Media); } catch { media = []; }
    if (!Array.isArray(media) || !media.length || !media.every((m) => m.id && m.path)) { stop('The picture or video is missing. Clear "Media status" and approve it again.'); continue; }
  }

  const own = channels.filter((c) => c.Active && c.Brand.length === 1 && c.Brand[0].id === brand.id
    && (format === 'video' || !VIDEO_ONLY.includes(c.Platform)));
  if (!own.length) { stop(`${brand.Name} has no channel with a Postiz ID for this format.`); continue; }

  // Two separate checks: our own channel list, and the group the channel has in Postiz.
  const problems = [];
  for (const channel of own) {
    const live = postiz.find((p) => p.id === channel['Postiz channel ID']);
    if (!live) problems.push(`${channel.Key} was not found in Postiz.`);
    else if (live.identifier !== channel.Platform) problems.push(`${channel.Key} is really a ${live.identifier} channel in Postiz.`);
    else if (live.customer?.name !== brand['Postiz group']) problems.push(`${channel.Key} is in the Postiz group "${live.customer?.name || 'none'}", not "${brand['Postiz group']}".`);
    else if (live.disabled || live.refreshNeeded) problems.push(`${channel.Key} must be reconnected in Postiz.`);
  }
  if (problems.length) { stop(problems.join(' ')); continue; }

  for (const channel of own) {
    output.push({ json: {
      ok: true,
      key: `${brief.id}:${channel.id}`,
      brief_id: brief.id,
      brand_id: brand.id,
      channel_id: channel.id,
      platform: channel.Platform,
      postiz_channel_id: channel['Postiz channel ID'],
      max_length: Number(channel['Max length']) || 500,
      format,
      ai_visuals: Boolean(brief.Visuals?.value) && brief.Visuals.value !== 'design',
      media: media.map((m) => ({ id: m.id, path: m.path })),
      brief: { title: brief.Title, angle: brief.Angle, offer: brief.Offer || '' },
      brand: {
        name: brand.Name, audience: brand.Audience, offer: brand.Offer, tone: brand.Tone,
        language: brand.Language || 'English', facts: lines(brand.Facts), banned: lines(brand['Banned claims']),
      },
      other_brands: brands.filter((b) => b.id !== brand.id).map((b) => b.Name),
      jobs_in_brief: own.length,
    } });
  }
}
return output;
