async () => {
  // IB 콘퍼런스 일정(마스터 지시 2026-12-04 "모든 IB Conference를 팔로업하라 … 어떤 IB Conference가 이뤄지고 있는지 해당 Conference의 스케줄").
  // `py radar/ib_conf.py --cal-code`가 시작·끝 날짜와 주최 정규식을 채운다. 출력 → 파일 → `py radar/ib_conf.py --cal-put <파일>`.
  // Fiscal.ai events_calendar(eventType=conference) — 전 세계 상장사. IB 주최 여부는 ib_conf.py가 제목으로 가른다.
  const HOST = new RegExp(__HOSTS__, "i");   // config/ib_conf.yaml hosts — 출력 크기를 줄이려고 여기서 먼저 거른다
  const out = [];
  let page = 1, total = 0;
  while (page <= 8) {
    const r = await codemode.events_calendar({ eventType: "conference", startDate: "__START__", endDate: "__END__", page, pageSize: 1000 });
    total = r.meta.totalCount;
    for (const e of r.data) if (HOST.test(e.title || "")) out.push([e.companyKey, e.displayNameEnglish, e.eventDate, e.eventDatetimeUtc, e.title, e.sector, e.eventStatus]);
    if (!r.meta.hasMore) break;
    page += 1;
  }
  console.log(JSON.stringify({ start: "__START__", end: "__END__", total, cols: ["key", "name", "date", "utc", "title", "sector", "status"], events: out }));
}
