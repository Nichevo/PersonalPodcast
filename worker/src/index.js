// Private podcast feed served from R2.
//   GET /<FEED_TOKEN>/feed.xml        RSS built from episodes.json in the bucket
//   GET /<FEED_TOKEN>/audio/<file>    the MP3, with Range support for podcast apps
//   GET /<FEED_TOKEN>/cover.jpg       optional cover art (upload cover.jpg to the bucket)
// Anything without the right token gets a plain 404, so the feed can't be found by guessing.

const esc = (s) =>
  String(s ?? "").replace(/[<>&'"]/g, (c) => ({ "<": "&lt;", ">": "&gt;", "&": "&amp;", "'": "&apos;", '"': "&quot;" })[c]);

const hms = (sec) => {
  const s = Math.max(0, Math.round(sec || 0));
  return [Math.floor(s / 3600), Math.floor((s % 3600) / 60), s % 60].map((n) => String(n).padStart(2, "0")).join(":");
};

async function feed(env, base) {
  const obj = await env.BUCKET.get("episodes.json");
  const episodes = obj ? await obj.json() : [];
  const hasCover = Boolean(await env.BUCKET.head("cover.jpg"));
  const items = episodes
    .map(
      (e) => `
    <item>
      <title>${esc(e.title)}</title>
      <description>${esc(e.summary)}</description>
      <guid isPermaLink="false">${esc(e.key)}</guid>
      <pubDate>${esc(e.published)}</pubDate>
      <enclosure url="${base}/${esc(e.key)}" length="${e.bytes || 0}" type="audio/mpeg"/>
      <itunes:duration>${hms(e.seconds)}</itunes:duration>
    </item>`
    )
    .join("");
  return `<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
  <channel>
    <title>${esc(env.SHOW_TITLE)}</title>
    <link>${base}/feed.xml</link>
    <description>${esc(env.SHOW_DESCRIPTION)}</description>
    <language>en</language>
    <itunes:author>${esc(env.SHOW_AUTHOR)}</itunes:author>
    <itunes:block>Yes</itunes:block>
    <itunes:explicit>false</itunes:explicit>
    ${hasCover ? `<itunes:image href="${base}/cover.jpg"/>` : ""}${items}
  </channel>
</rss>`;
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const [token, ...rest] = url.pathname.split("/").filter(Boolean);
    if (!env.FEED_TOKEN || token !== env.FEED_TOKEN) return new Response("Not found", { status: 404 });
    const path = rest.join("/");
    const base = `${url.origin}/${token}`;

    if (path === "feed.xml") {
      return new Response(await feed(env, base), {
        headers: { "content-type": "application/rss+xml; charset=utf-8", "cache-control": "max-age=300" },
      });
    }

    if (path === "cover.jpg" || /^audio\/[\w.-]+\.mp3$/.test(path)) {
      const obj = await env.BUCKET.get(path, { range: request.headers, onlyIf: request.headers });
      if (!obj) return new Response("Not found", { status: 404 });
      const headers = new Headers();
      obj.writeHttpMetadata(headers);
      headers.set("etag", obj.httpEtag);
      headers.set("accept-ranges", "bytes");
      if (!("body" in obj)) return new Response(null, { status: 304, headers });
      if (obj.range && request.headers.has("range")) {
        const start = obj.range.offset ?? obj.size - obj.range.suffix;
        const length = obj.range.length ?? obj.size - start;
        headers.set("content-range", `bytes ${start}-${start + length - 1}/${obj.size}`);
        headers.set("content-length", String(length));
        return new Response(request.method === "HEAD" ? null : obj.body, { status: 206, headers });
      }
      headers.set("content-length", String(obj.size));
      return new Response(request.method === "HEAD" ? null : obj.body, { headers });
    }

    return new Response("Not found", { status: 404 });
  },
};
