// Builds the Postiz draft from the caption that is saved in Baserow.
const job = $('Row ready').first().json;
const caption = job.caption || $('Check caption').first().json.caption;
const escape = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const html = caption.split('\n').map((line) => `<p>${escape(line)}</p>`).join('');
const settings = {
  instagram: { post_type: 'post' },
  'instagram-standalone': { post_type: 'post' },
  x: { who_can_reply_post: 'everyone' },
  youtube: { title: job.brief.title.slice(0, 100), type: 'public', selfDeclaredMadeForKids: 'no', tags: [], made_with_ai: job.ai_visuals === true },
  // Only you can see it until you change this in Postiz. TikTok requires that for apps it has not reviewed yet.
  tiktok: {
    title: job.brief.title.slice(0, 90), privacy_level: 'SELF_ONLY', duet: false, stitch: false, comment: true, autoAddMusic: 'no',
    brand_content_toggle: false, brand_organic_toggle: false, video_made_with_ai: true, content_posting_method: 'DIRECT_POST',
  },
}[job.platform] || {};
// Networks that take fewer pictures get the first slide only, so a story is never cut in half.
const limit = { x: 4, bluesky: 4, mastodon: 4, instagram: 10, 'instagram-standalone': 10 }[job.platform] || 20;
const media = job.media.length > limit ? job.media.slice(0, 1) : job.media;
const day = 24 * 60 * 60 * 1000;
return [{ json: {
  ...job,
  caption,
  search_from: new Date(Date.now() - 60 * day).toISOString(),
  search_to: new Date(Date.now() + 60 * day).toISOString(),
  draft: {
    // Always a draft. Postiz needs a date, but a draft is never published by itself.
    type: 'draft',
    date: new Date(Date.now() + day).toISOString(),
    shortLink: false,
    tags: [],
    posts: [{
      integration: { id: job.postiz_channel_id },
      value: [{ content: html, image: media }],
      settings: { __type: job.platform, ...settings },
    }],
  },
} }];
