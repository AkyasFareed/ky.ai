"""Synthetic fixtures for PISS-KTB tests (written for tests; not copies of real posts)."""

import json
from typing import Any

import httpx

BLOG = "1234567890123456789"
ARABIC_1 = "وَيَجِبُ غَسْلُ الْوَجْهِ وَالْيَدَيْنِ إِلَى الْمِرْفَقَيْنِ فِي الْوُضُوْءِ"
ARABIC_2 = "(قَوْلُهُ: وَالنِّيَّةُ) أَيْ نِيَّةُ رَفْعِ الْحَدَثِ"
ROBOTS_OK = (
    "User-agent: Mediapartners-Google\nDisallow: \n\n"
    "User-agent: *\nDisallow: /search\nDisallow: /share-widget\nAllow: /\n"
)

SYNTHETIC_HTML = (
    "<b>PERTANYAAN :</b><br /><br />Assalamu'alaikum, izin bertanya apakah wudhu batal "
    "jika lupa niat? Hubungi saya di test.user@example.com atau 0812-3456-7890 "
    "&amp; @budi_handle. Terima kasih. [<b>Budi Santoso</b>].<br /><br />"
    "<b>JAWABAN :</b><br /><div>Wa'alaikumussalam. Niat wajib menurut madzhab Syafi'i, "
    "sebagaimana dalam kitab Fathul Qorib karya Syaikh Ibnu Qasim al-Ghazi hal. 12 :</div>"
    f"<div>{ARABIC_1}</div><div><br /></div>"
    "<p>Lihat juga I'anatut Tholibin juz 1 hal. 45 dan kitab thaharah pada umumnya.</p>"
    f"<p>[ {ARABIC_2} ]</p>"
    "<p>( اعانة الطالبين ج ١ ص ٤٥ )</p>"
    "<p>وفي كتاب «المجموع شرح المهذب» تفصيل</p>"
    "<p>Referensi lain: [QS. Al-Maidah: 6] dan [Fathul Muin juz 1 hal 30].</p>"
    "<p>Wallohu a'lam. [<b>Ustadz Ahmad, Kang Rofiq</b>].</p><br />"
    'LINK ASAL :<br /><a href="https://www.facebook.com/groups/x/posts/1">'
    "https://www.facebook.com/groups/x/posts/1</a><br />"
)


def make_entry(
    post_id: str = "1111111111111111111",
    *,
    html: str = SYNTHETIC_HTML,
    title: str = "9001. HUKUM LUPA NIAT WUDHU ?",
    labels: tuple[str, ...] = ("Fiqih Thoharoh",),
    author: str = "Unknown",
    path: str = "/2026/01/9001.html",
) -> dict[str, Any]:
    return {
        "id": {"$t": f"tag:blogger.com,1999:blog-{BLOG}.post-{post_id}"},
        "published": {"$t": "2026-01-02T03:04:05.000+07:00"},
        "updated": {"$t": "2026-01-03T03:04:05.000+07:00"},
        "category": [
            {"scheme": "http://www.blogger.com/atom/ns#", "term": label} for label in labels
        ],
        "title": {"type": "text", "$t": title},
        "content": {"type": "html", "$t": html},
        "link": [
            {"rel": "alternate", "type": "text/html", "href": f"https://www.piss-ktb.com{path}"}
        ],
        "author": [{"name": {"$t": author}, "email": {"$t": "noreply@blogger.com"}}],
    }


def make_feed(
    entries: list[dict[str, Any]],
    *,
    total: int | None = None,
    has_next: bool = False,
    labels: tuple[str, ...] = ("Fiqih Shalat", "Fiqih Thoharoh", "Fiqih Nikah", "Kajian Kitab"),
) -> dict[str, Any]:
    links = [{"rel": "alternate", "href": "https://www.piss-ktb.com/"}]
    if has_next:
        links.append({"rel": "next", "href": "https://www.blogger.com/feeds/x?start-index=9"})
    feed: dict[str, Any] = {
        "category": [{"term": label} for label in labels],
        "link": links,
        "openSearch$startIndex": {"$t": "1"},
        "openSearch$itemsPerPage": {"$t": str(len(entries))},
        "entry": entries,
    }
    if total is not None:
        feed["openSearch$totalResults"] = {"$t": str(total)}
    return {"version": "1.0", "encoding": "UTF-8", "feed": feed}


class FakeSite:
    """httpx.MockTransport handler emulating robots.txt + the Blogger JSON feed."""

    def __init__(self, robots: str = ROBOTS_OK, robots_status: int = 200) -> None:
        self.robots = robots
        self.robots_status = robots_status
        self.requests: list[httpx.Request] = []
        self.queue: list[httpx.Response] = []
        self.entries = [
            make_entry("1111111111111111111"),
            make_entry(
                "2222222222222222222",
                title="9002. SHALAT JAMAK",
                labels=("Fiqih Shalat",),
                path="/2026/01/9002.html",
            ),
        ]

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if path == "/robots.txt":
            return httpx.Response(self.robots_status, text=self.robots)
        if self.queue:
            return self.queue.pop(0)
        params = request.url.params
        if path.startswith("/feeds/posts/default/") and "/-/" not in path:
            post_id = path.rsplit("/", 1)[-1]
            for entry in self.entries:
                if entry["id"]["$t"].endswith(post_id):
                    return _json({"entry": entry})
            return httpx.Response(404, text="Post not found")
        if params.get("path"):
            hits = [e for e in self.entries if e["link"][0]["href"].endswith(params["path"])]
            return _json(make_feed(hits))
        entries = list(self.entries)
        if "/-/" in path:
            label = httpx.URL(str(request.url)).path.split("/-/", 1)[1]
            entries = [e for e in entries if any(c["term"] == label for c in e["category"])]
        query = params.get("q")
        if query:
            entries = [
                e
                for e in entries
                if query.casefold() in (e["content"]["$t"] + e["title"]["$t"]).casefold()
            ]
        start = int(params.get("start-index", "1"))
        size = int(params.get("max-results", "25"))
        window = entries[start - 1 : start - 1 + size]
        has_next = start - 1 + size < len(entries)
        return _json(make_feed(window, total=len(entries), has_next=has_next))


def _json(payload: dict[str, Any], **headers: str) -> httpx.Response:
    return httpx.Response(
        200,
        content=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=UTF-8", **headers},
    )


def json_response(payload: dict[str, Any], **headers: str) -> httpx.Response:
    return _json(payload, **headers)
