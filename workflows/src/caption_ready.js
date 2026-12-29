// Builds the Postiz draft from the caption that is saved in Baserow.
const job = $('Row ready').first().json;
const caption = job.caption || $('Check caption').first().json.caption;
const escape = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const html = caption.split('\n').map((line) => `<p>${escape(line)}</p>`).join('');
const settings = {
  instagram: { post_type: 'post' },
  'instagram-standalone': { post_type: 'post' },
  x: { who_can_reply_post: 'everyone' },
}[job.platform] || {};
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
      value: [{ content: html, image: [] }],
      settings: { __type: job.platform, ...settings },
    }],
  },
} }];
