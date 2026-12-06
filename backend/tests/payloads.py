MANGA_ID = "11111111-1111-1111-1111-111111111111"
CHAPTER_ID = "22222222-2222-2222-2222-222222222222"

MANGADEX_MANGA = {
    "id": MANGA_ID,
    "attributes": {
        "title": {"en": "Frieren"},
        "altTitles": [{"ja": "葬送のフリーレン"}],
        "description": {"en": "A journey after the hero's victory."},
        "status": "ongoing",
        "originalLanguage": "ja",
        "tags": [
            {"attributes": {"name": {"en": "Fantasy"}}},
        ],
    },
    "relationships": [
        {"type": "cover_art", "attributes": {"fileName": "cover.jpg"}},
        {"type": "author", "attributes": {"name": "Kanehito Yamada"}},
    ],
}

MANGADEX_CHAPTER = {
    "id": CHAPTER_ID,
    "attributes": {
        "chapter": "1.5",
        "title": "A new journey",
        "translatedLanguage": "id",
        "publishAt": "2026-01-01T00:00:00+00:00",
        "pages": 20,
    },
}

MANGADEX_SEARCH = {"result": "ok", "data": [MANGADEX_MANGA], "total": 1}
MANGADEX_DETAIL = {"result": "ok", "data": MANGADEX_MANGA}
MANGADEX_FEED = {"result": "ok", "data": [MANGADEX_CHAPTER], "total": 1}
MANGADEX_PAGES = {
    "result": "ok",
    "baseUrl": "https://uploads.mangadex.example",
    "chapter": {"hash": "hash-1", "data": ["001.png", "002.png"]},
}

CONSUMET_SEARCH = {
    "currentPage": 1,
    "hasNextPage": False,
    "results": [
        {
            "id": "4886/frieren",
            "title": "Frieren",
            "altTitles": ["Sousou no Frieren"],
            "image": "https://images.example/frieren.jpg",
        }
    ],
}

CONSUMET_DETAIL = {
    **CONSUMET_SEARCH["results"][0],
    "description": "A fantasy story",
    "genres": ["Fantasy"],
    "status": "Ongoing",
    "authors": ["Kanehito Yamada"],
    "chapters": [
        {"id": "4886/chapter-1", "chapter": "1", "title": "Chapter 1", "pages": 18},
    ],
}

CONSUMET_PAGES = [
    {
        "page": 1,
        "img": "https://images.example/chapter-1/001.jpg",
        "headerForImage": {"Referer": "https://images.example/", "Authorization": "do-not-forward"},
    }
]

SEARCH_HTML = """
<html><body><div class="bge">
<a href="/manga/frieren-bahasa-indonesia/"><h3>Frieren</h3><img data-src="/covers/frieren.jpg"></a>
<div class="status">Ongoing</div><div class="desc">A fantasy story</div>
</div></body></html>
"""

DETAIL_HTML = """
<html><body>
<h1 id="Judul">Frieren</h1><div class="alternative">Sousou no Frieren</div>
<div class="ims"><img data-src="/covers/frieren.jpg"></div>
<div class="status">Ongoing</div><div class="author">Kanehito Yamada</div>
<p id="Sinopsis">A fantasy story</p><div class="genre"><a>Fantasy</a></div>
<table id="Daftar_Chapter"><tr>
<td class="judulseries"><a href="/chapter/frieren-chapter-1-bahasa-indonesia/">Chapter 1</a></td>
<td class="tanggalseries" datetime="2026-01-01T00:00:00+00:00">1 Jan 2026</td>
</tr></table>
<div id="Baca_Komik"><img data-src="/chapter-1/001.jpg" width="800" height="1200"></div>
</body></html>
"""

WEST_SEARCH_HTML = (
    SEARCH_HTML.replace('class="bge"', 'class="bs"')
    .replace("<h3>", '<div class="tt"><h3>')
    .replace("</h3>", "</h3></div>")
)
WEST_DETAIL_HTML = (
    DETAIL_HTML.replace('id="Judul"', 'class="entry-title"')
    .replace('class="ims"', 'class="thumb"')
    .replace('id="Daftar_Chapter"', 'id="chapter_list"')
)
