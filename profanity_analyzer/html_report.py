"""Генерация красивого автономного HTML-отчёта (без внешних зависимостей и CDN)."""
from __future__ import annotations

import html
from typing import List

from . import __version__
from .analysis import AnalysisResult, MessageHit, UserStats
from .detector import INSULT, MAT
from .textutil import (
    decl,
    fmt_dec,
    fmt_int,
    fmt_pct,
    format_date,
    highlight_segments,
    plural,
)

_DOT_COLORS = (
    "#ff4d6d", "#ffb703", "#4cc9f0", "#b388ff", "#52b788",
    "#f72585", "#fb8500", "#90be6d", "#60a5fa", "#f472b6",
)


def _esc(value) -> str:
    return html.escape(str(value), quote=True)


def _dot(index: int) -> str:
    return _DOT_COLORS[index % len(_DOT_COLORS)]


def _render_hit_html(hit: MessageHit, max_length: int = 280) -> str:
    parts: List[str] = []
    for chunk, category in highlight_segments(hit.text, hit.matches, max_length):
        chunk = chunk.replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
        escaped = _esc(chunk)
        if category == MAT:
            parts.append(f'<mark class="mat">{escaped}</mark>')
        elif category == INSULT:
            parts.append(f'<mark class="ins">{escaped}</mark>')
        else:
            parts.append(escaped)
    return "".join(parts)


def _podium_html(result: AnalysisResult) -> str:
    top = result.ranking[:3]
    if not top:
        return ""
    max_count = max((u.mat_count for u in top), default=0) or 1
    display_order = []
    if len(top) >= 2:
        display_order.append((2, top[1], "silver", "🥈"))
    display_order.append((1, top[0], "gold", "🥇"))
    if len(top) >= 3:
        display_order.append((3, top[2], "bronze", "🥉"))

    cards: List[str] = []
    for place, user, css_class, medal in display_order:
        favorite = ""
        if user.favorite:
            favorite = f'<div class="podium-fav">любимое слово: «{_esc(user.favorite)}» ×{fmt_int(user.top_words[0][1])}</div>'
        elif user.mat_count == 0:
            favorite = '<div class="podium-fav">😇 ни одного мата</div>'
        cards.append(
            f'<div class="podium-card {css_class}">'
            f'<div class="podium-emoji">{medal}</div>'
            f'<div class="podium-place">{place}-е место</div>'
            f'<div class="podium-name">{_esc(user.display_name)}</div>'
            f'<div class="podium-count">{decl(user.mat_count, "мат", "мата", "матов")}</div>'
            f'<div class="podium-meta">{fmt_pct(user.share)} сообщений · {fmt_dec(user.rate)} матов / 100 сообщ.</div>'
            f"{favorite}</div>"
        )
    return '<div class="podium">' + "".join(cards) + "</div>"


def _leaderboard_html(result: AnalysisResult) -> str:
    if not result.ranking:
        return '<p class="note">Нет данных для рейтинга.</p>'
    max_count = max((u.mat_count for u in result.ranking), default=0)
    champion_uid = result.awards.champion.uid if result.awards.champion else None
    rows: List[str] = []
    for place, user in enumerate(result.ranking, start=1):
        color = _dot(place - 1)
        bar_pct = (user.mat_count / max_count * 100.0) if max_count and user.mat_count else 0.0
        chips = ""
        if champion_uid == user.uid:
            chips += '<span class="chip gold">чемпион</span>'
        if user.mat_count == 0 and user.messages > 0:
            chips += '<span class="chip green">святоша</span>'
        medal = {1: "🥇", 2: "🥈", 3: "🥉"}.get(place)
        rank_html = f'<span class="medal">{medal}</span> {place}' if medal else f"#{place}"
        favorite_html = f'<span class="fav">«{_esc(user.favorite)}»</span>' if user.favorite else '<span class="muted">—</span>'
        rows.append(
            f'<tr data-rank="{place}" data-name="{_esc(user.display_name.casefold())}" '
            f'data-messages="{user.messages}" data-mats="{user.mat_count}" '
            f'data-share="{user.share:.4f}" data-rate="{user.rate:.4f}" '
            f'data-insults="{user.insult_count}">'
            f'<td class="rank">{rank_html}</td>'
            f'<td class="name"><span class="dot" style="background:{color}"></span>{_esc(user.display_name)}{chips}</td>'
            f'<td class="num">{fmt_int(user.messages)}</td>'
            f'<td class="num"><div class="cell-bar"><b>{fmt_int(user.mat_count)}</b>'
            f'<span class="mini-track"><i style="width:{bar_pct:.1f}%"></i></span></div></td>'
            f'<td class="num">{fmt_pct(user.share)}</td>'
            f'<td class="num">{fmt_dec(user.rate)}</td>'
            f'<td class="num">{fmt_int(user.insult_count)}</td>'
            f"<td>{favorite_html}</td>"
            f"</tr>"
        )
    return (
        '<div class="table-scroll"><table id="leaderboard">'
        "<thead><tr>"
        '<th class="num">#</th>'
        '<th data-sort="name" class="sortable">Участник</th>'
        '<th data-sort="messages" class="sortable num">Сообщ.</th>'
        '<th data-sort="mats" class="sortable num">Матов</th>'
        '<th data-sort="share" class="sortable num">% с матом</th>'
        '<th data-sort="rate" class="sortable num">Мат/100</th>'
        '<th data-sort="insults" class="sortable num">Оскорб.</th>'
        "<th>Любимое слово</th>"
        "</tr></thead>"
        "<tbody>" + "".join(rows) + "</tbody></table></div>"
    )


def _words_html(result: AnalysisResult, top_n: int) -> str:
    words = result.top_words_with_category(top_n)
    if not words:
        return '<p class="note">Мат и оскорбления не найдены — топ-слов пока нет.</p>'
    max_count = words[0][1] or 1
    rows: List[str] = []
    for word, count, category in words:
        width = max(4.0, count / max_count * 100.0)
        tag_class = "mat" if category == MAT else "insult"
        tag_label = "мат" if category == MAT else "оскорбление"
        rows.append(
            '<div class="word-row">'
            f'<div class="word-name">{_esc(word)}<span class="tag {tag_class}">{tag_label}</span></div>'
            f'<div class="word-track"><div class="word-fill {tag_class}" style="width:{width:.1f}%"></div></div>'
            f'<div class="word-count">×{fmt_int(count)}</div>'
            "</div>"
        )
    return '<div class="words">' + "".join(rows) + "</div>"


def _awards_html(result: AnalysisResult) -> str:
    awards = result.awards
    cards: List[str] = []
    if awards.champion is not None:
        champ = awards.champion
        cards.append(
            '<div class="award"><div class="award-title">🥇 Мат-чемпион</div>'
            f'<div class="award-name">{_esc(champ.display_name)}</div>'
            f'<div class="award-note">{decl(champ.mat_count, "мат", "мата", "матов")} · '
            f"{fmt_dec(champ.rate)} на 100 сообщений</div></div>"
        )
    if awards.density is not None:
        dense = awards.density
        cards.append(
            '<div class="award"><div class="award-title">🔥 Максимальная плотность</div>'
            f'<div class="award-name">{_esc(dense.display_name)}</div>'
            f'<div class="award-note">{fmt_dec(dense.rate)} матов на 100 сообщений</div></div>'
        )
    if awards.marathon is not None:
        runner = awards.marathon
        cards.append(
            '<div class="award"><div class="award-title">🏃 Марафон</div>'
            f'<div class="award-name">{_esc(runner.display_name)}</div>'
            f'<div class="award-note">{runner.max_streak} '
            f'{plural(runner.max_streak, "сообщение", "сообщения", "сообщений")} подряд с матом</div></div>'
        )
    html_parts: List[str] = []
    if cards:
        html_parts.append('<div class="awards-grid">' + "".join(cards) + "</div>")
    if awards.saints:
        chips = "".join(f'<span class="saint-chip">😇 {_esc(user.display_name)}</span>' for user in awards.saints)
        html_parts.append(f'<div class="awards-grid"><div class="award" style="grid-column:1/-1">'
                          f'<div class="award-title">😇 Святоши — ни одного мата</div>'
                          f'<div class="saints">{chips}</div></div></div>')
    if not html_parts:
        return '<p class="note">Номинаций пока нет: либо все молчат, либо все уже всё сказали.</p>'
    return "".join(html_parts)


def _details_html(result: AnalysisResult, max_messages: int) -> str:
    blocks: List[str] = []
    for place, user in enumerate(result.ranking, start=1):
        if not user.hits:
            continue
        hits = user.hits if max_messages <= 0 else user.hits[:max_messages]
        messages_html: List[str] = []
        for hit in hits:
            date_text = format_date(hit.date) if hit.date else (hit.date_raw or "—")
            messages_html.append(
                f'<div class="msg"><time>{_esc(date_text)}</time>'
                f'<div class="msg-text">{_render_hit_html(hit)}</div></div>'
            )
        if len(hits) < len(user.hits):
            messages_html.append(
                f'<p class="note">Показаны первые {fmt_int(len(hits))} из {fmt_int(len(user.hits))} сообщений. '
                f"Полный список — в TXT- или JSON-отчёте.</p>"
            )
        blocks.append(
            f'<details class="user-block"><summary><span class="dot" style="background:{_dot(place - 1)}"></span>'
            f'<span>{_esc(user.display_name)}</span>'
            f'<span class="muted">{decl(user.mat_count, "мат", "мата", "матов")} · '
            f'{decl(len(user.hits), "сообщение", "сообщения", "сообщений")} с матом</span></summary>'
            f'<div class="msgs">{"".join(messages_html)}</div></details>'
        )
    if not blocks:
        return '<p class="note">Сообщений с матом не найдено — идеальная компания!</p>'
    return "".join(blocks)


def build_html(result: AnalysisResult, top_n: int = 10, max_messages: int = 500) -> str:
    """Собирает автономный HTML-отчёт со всей статистикой и сортируемой таблицей."""
    stats = [
        (fmt_int(result.total_mat), "матов найдено"),
        (fmt_int(result.total_profane_messages), "сообщений с матом"),
        (fmt_pct(result.overall_share), "сообщений содержат мат"),
        (fmt_dec(result.overall_rate), "матов на 100 сообщений"),
        (fmt_int(result.total_insults), "оскорблений"),
        (fmt_int(len(result.top_words)), "уникальных матерных корней"),
    ]
    stats_html = "".join(
        f'<div class="stat"><div class="stat-val">{value}</div><div class="stat-lbl">{label}</div></div>'
        for value, label in stats
    )

    source_note = f" · источник: {_esc(result.source_path)}" if result.source_path else ""
    if result.total_mat == 0:
        podium_hint = "В этой компании никто не матерится — все святоши 😇"
    else:
        podium_hint = "Тройка лидеров по количеству найденных матов. Нажмите на заголовки таблицы ниже, чтобы отсортировать её по другому столбцу."
    if max_messages > 0:
        details_hint = f"Показаны первые {fmt_int(max_messages)} сообщений на участника. Полные списки — в TXT/JSON-отчётах."
    else:
        details_hint = "Показаны все сообщения."

    body = f"""
  <header class="hero">
    <div class="hero-top">
      <span class="badge">Telegram Profanity Analyzer</span>
      <span class="badge ghost">отчёт от {result.generated_at.strftime('%d.%m.%Y %H:%M')}</span>
    </div>
    <h1>Кто матерится больше?</h1>
    <p class="chat-name">Чат «{_esc(result.chat_name)}»</p>
    <p class="sub">Проанализировано {decl(result.total_messages, 'сообщение', 'сообщения', 'сообщений')} от {len(result.users)} {plural(len(result.users), 'участника', 'участников', 'участников')}{source_note}</p>
  </header>

  <section class="stats-grid">{stats_html}</section>

  <section class="card">
    <h2>🏆 Пьедестал почёта</h2>
    <p class="hint">{podium_hint}</p>
    {_podium_html(result)}
  </section>

  <section class="card">
    <h2>Рейтинг участников</h2>
    <p class="hint">Клик по заголовку столбца сортирует таблицу. «% с матом» — доля сообщений участника, где встретился хотя бы один мат; «Мат/100» — матов на 100 сообщений.</p>
    {_leaderboard_html(result)}
  </section>

  <section class="card">
    <h2>Топ-слова чата</h2>
    <p class="hint">Частота матерных корней и оскорблений среди выбранных участников. Формы объединены по корню: «ебать» — это и «ебать», и «заебал», и «ёбаный».</p>
    {_words_html(result, top_n)}
  </section>

  <section class="card">
    <h2>Номинации</h2>
    {_awards_html(result)}
  </section>

  <section class="card">
    <h2>Сообщения с матом</h2>
    <p class="hint">{details_hint}</p>
    {_details_html(result, max_messages)}
  </section>

  <footer>Сделано для друзей · Telegram Profanity Analyzer v{__version__} · by lmuerte</footer>
"""
    return (
        "<!DOCTYPE html>\n"
        '<html lang="ru">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>Мат-отчёт · {_esc(result.chat_name)}</title>\n"
        f"<style>{_CSS}</style>\n</head>\n<body>\n<div class=\"wrap\">{body}</div>\n"
        f"<script>{_JS}</script>\n</body>\n</html>\n"
    )


_CSS = """
:root{--bg:#0b0d14;--card:#151a2c;--card2:#1b2138;--line:rgba(255,255,255,.08);--text:#eef1f8;--muted:#8d97b5;--red:#ff4d6d;--red2:#ff7a59;--orange:#ffa94d;--gold:#ffd166;--green:#4ade80;--cyan:#4cc9f0}
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{background:radial-gradient(1200px 600px at 10% -10%,rgba(255,77,109,.18),transparent 60%),radial-gradient(1000px 500px at 100% 0%,rgba(76,201,240,.12),transparent 55%),var(--bg);color:var(--text);font-family:"Segoe UI",system-ui,-apple-system,"Inter",Roboto,Arial,sans-serif;line-height:1.5;min-height:100vh}
.wrap{max-width:1120px;margin:0 auto;padding:32px 20px 60px}
.hero{padding:8px 0 20px}
.hero-top{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:14px}
.badge{display:inline-flex;align-items:center;gap:6px;padding:5px 12px;border-radius:999px;background:rgba(255,77,109,.15);border:1px solid rgba(255,77,109,.35);color:#ffb3c0;font-size:12px;font-weight:600;letter-spacing:.04em;text-transform:uppercase}
.badge.ghost{background:rgba(255,255,255,.04);border-color:var(--line);color:var(--muted)}
h1{font-size:clamp(30px,5vw,52px);line-height:1.05;margin:0 0 8px;letter-spacing:-.02em;background:linear-gradient(90deg,#fff 10%,#ffd166 50%,#ff4d6d 95%);-webkit-background-clip:text;background-clip:text;color:transparent}
.chat-name{font-size:20px;font-weight:600;margin:0 0 6px;overflow-wrap:anywhere}
.sub{color:var(--muted);margin:0;font-size:14px;overflow-wrap:anywhere}
.stats-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:14px;margin:22px 0}
.stat{background:linear-gradient(180deg,var(--card2),var(--card));border:1px solid var(--line);border-radius:18px;padding:18px 18px 16px;position:relative;overflow:hidden}
.stat::after{content:"";position:absolute;right:-30px;bottom:-50px;width:120px;height:120px;background:radial-gradient(circle,rgba(255,77,109,.25),transparent 70%);pointer-events:none}
.stat-val{font-size:30px;font-weight:800;letter-spacing:-.02em}
.stat-lbl{color:var(--muted);font-size:13px;margin-top:2px}
.card{background:linear-gradient(180deg,rgba(27,33,56,.85),rgba(21,26,44,.92));border:1px solid var(--line);border-radius:22px;padding:24px;margin:18px 0;box-shadow:0 18px 50px rgba(0,0,0,.25)}
.card h2{margin:0 0 6px;font-size:21px;letter-spacing:-.01em}
.hint{color:var(--muted);font-size:13px;margin:0 0 14px}
.podium{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;align-items:stretch;margin-top:16px}
.podium-card{background:linear-gradient(180deg,var(--card2),var(--card));border:1px solid var(--line);border-radius:20px;padding:20px 18px;text-align:center;position:relative}
.podium-card.gold{border-color:rgba(255,209,102,.5);background:linear-gradient(180deg,rgba(255,209,102,.14),var(--card));transform:translateY(-6px);box-shadow:0 20px 46px rgba(255,180,50,.12)}
.podium-card.silver{border-color:rgba(203,213,225,.35)}
.podium-card.bronze{border-color:rgba(224,142,90,.35)}
.podium-emoji{font-size:38px;line-height:1}
.podium-place{font-size:12px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);margin-top:4px}
.podium-name{font-size:19px;font-weight:700;margin:6px 0 2px;word-break:break-word}
.podium-count{font-size:26px;font-weight:800;color:var(--red2)}
.podium-meta{font-size:13px;color:var(--muted);margin-top:6px}
.podium-fav{font-size:13px;margin-top:8px;color:#ffd6a5}
.table-scroll{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:14px}
th,td{padding:11px 9px;text-align:left;border-bottom:1px solid var(--line);white-space:nowrap}
th{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.06em;font-weight:600;user-select:none}
th.num,td.num{text-align:right}
th.sortable{cursor:pointer}
th.sortable:hover{color:var(--text)}
th.sorted-asc::after{content:" ▲";font-size:10px}
th.sorted-desc::after{content:" ▼";font-size:10px}
tbody tr:hover{background:rgba(255,255,255,.025)}
td.rank{font-weight:700}
td.name{font-weight:600}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:8px;vertical-align:middle}
.chip{display:inline-block;margin-left:8px;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:700;vertical-align:middle}
.chip.gold{background:rgba(255,209,102,.15);color:#ffd166;border:1px solid rgba(255,209,102,.4)}
.chip.green{background:rgba(74,222,128,.12);color:#86efac;border:1px solid rgba(74,222,128,.35)}
.cell-bar{display:flex;align-items:center;justify-content:flex-end;gap:8px}
.mini-track{display:inline-block;width:56px;height:7px;border-radius:99px;background:rgba(255,255,255,.08);overflow:hidden}
.mini-track i{display:block;height:100%;border-radius:99px;background:linear-gradient(90deg,var(--red),var(--gold))}
.fav{color:#ffd6a5}
.muted{color:var(--muted)}
.words{display:flex;flex-direction:column;gap:10px;margin-top:14px}
.word-row{display:grid;grid-template-columns:minmax(130px,220px) 1fr auto;gap:12px;align-items:center}
.word-name{font-weight:700;overflow-wrap:anywhere}
.tag{display:inline-block;margin-left:8px;font-size:10px;padding:2px 6px;border-radius:6px;vertical-align:middle;font-weight:700;letter-spacing:.04em;text-transform:uppercase}
.tag.mat{background:rgba(255,77,109,.16);color:#ff8fa3}
.tag.insult{background:rgba(255,169,77,.16);color:#ffc078}
.word-track{height:12px;border-radius:99px;background:rgba(255,255,255,.06);overflow:hidden}
.word-fill{height:100%;border-radius:99px}
.word-fill.mat{background:linear-gradient(90deg,#ff4d6d,#ffb703)}
.word-fill.insult{background:linear-gradient(90deg,#ffa94d,#ffd166)}
.word-count{font-weight:700;color:var(--muted);font-variant-numeric:tabular-nums}
.awards-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin-top:12px}
.award{background:rgba(255,255,255,.03);border:1px solid var(--line);border-radius:16px;padding:14px 16px}
.award-title{font-size:12px;text-transform:uppercase;letter-spacing:.07em;color:var(--muted);margin-bottom:4px}
.award-name{font-weight:700;font-size:16px}
.award-note{color:var(--muted);font-size:13px;margin-top:2px}
.saints{display:flex;flex-wrap:wrap;gap:8px;margin-top:8px}
.saint-chip{padding:6px 12px;border-radius:999px;background:rgba(74,222,128,.1);border:1px solid rgba(74,222,128,.3);color:#a7f3d0;font-size:13px}
details.user-block{border:1px solid var(--line);border-radius:14px;margin-top:10px;background:rgba(255,255,255,.02);overflow:hidden}
details.user-block summary{cursor:pointer;padding:13px 16px;font-weight:600;list-style:none;display:flex;align-items:center;gap:8px;flex-wrap:wrap}
details.user-block summary::-webkit-details-marker{display:none}
details.user-block summary::before{content:"▸";color:var(--muted);transition:transform .15s ease}
details.user-block[open] summary::before{transform:rotate(90deg)}
details.user-block summary .muted{font-weight:400;font-size:13px;margin-left:auto}
.msgs{padding:4px 16px 14px;border-top:1px solid var(--line)}
.msg{display:grid;grid-template-columns:130px 1fr;gap:12px;padding:8px 0;border-bottom:1px dashed rgba(255,255,255,.06);font-size:14px}
.msg:last-child{border-bottom:none}
.msg time{color:var(--muted);font-size:12px;padding-top:2px;font-variant-numeric:tabular-nums}
.msg-text{overflow-wrap:anywhere}
mark.mat{background:rgba(255,77,109,.22);color:#ffb3c0;padding:1px 4px;border-radius:5px;font-weight:700}
mark.ins{background:rgba(255,169,77,.2);color:#ffc078;padding:1px 4px;border-radius:5px;font-weight:700}
.note{color:var(--muted);font-size:13px;margin:10px 0 0}
footer{text-align:center;color:var(--muted);font-size:13px;margin-top:26px}
@media(max-width:720px){.podium{grid-template-columns:1fr}.podium-card.gold{transform:none}.msg{grid-template-columns:1fr;gap:2px}.word-row{grid-template-columns:1fr auto}.word-track{grid-column:1/-1}}
"""

_JS = """
(function(){
  var table = document.getElementById('leaderboard');
  if (!table) return;
  var tbody = table.querySelector('tbody');
  var headers = table.querySelectorAll('th[data-sort]');
  var currentKey = null, dir = -1;
  headers.forEach(function(th){
    th.addEventListener('click', function(){
      var key = th.getAttribute('data-sort');
      if (currentKey === key) { dir = -dir; } else { currentKey = key; dir = (key === 'name') ? 1 : -1; }
      var rows = Array.prototype.slice.call(tbody.querySelectorAll('tr'));
      rows.sort(function(a, b){
        var av = a.getAttribute('data-' + key) || '';
        var bv = b.getAttribute('data-' + key) || '';
        var cmp;
        if (key === 'name') { cmp = av.localeCompare(bv, 'ru'); }
        else { cmp = parseFloat(av) - parseFloat(bv); }
        return cmp * dir;
      });
      rows.forEach(function(row){ tbody.appendChild(row); });
      headers.forEach(function(h){ h.classList.remove('sorted-asc', 'sorted-desc'); });
      th.classList.add(dir > 0 ? 'sorted-asc' : 'sorted-desc');
    });
  });
})();
"""
