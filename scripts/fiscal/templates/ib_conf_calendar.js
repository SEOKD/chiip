async () => {
  // nocache — 폴링 본보기: 공용 캐시(.claude/hooks/connector_budget.py)를 건너뛴다(같은 코드라도 새 결과가 필요, ADR-052)
  // IB 콘퍼런스 일정(마스터 지시 2026-12-04 "모든 IB Conference를 팔로업하라 … 어떤 IB Conference가 이뤄지고 있는지 해당 Conference의 스케줄").
  // `py radar/ib_conf.py --cal-code`가 시작·끝 날짜와 주최 정규식을 채운다. 출력 → 파일 → `py radar/ib_conf.py --cal-put <파일>`.
  // Fiscal.ai events_calendar(eventType=conference) — 전 세계 상장사. IB 주최 여부는 ib_conf.py가 제목으로 가른다.
  const HOST = new RegExp(__HOSTS__, "i");   // config/ib_conf.yaml hosts — 출력 크기를 줄이려고 여기서 먼저 거른다
  // 회사 자체 IR 행사(Investor Day·Capital Markets Day·Quantum Day 등)도 — 마스터 지시 2026-12-09 "기업 자체의 어닝콜 외 인베스터 데이도 팔로업하라"
  const OWN = new RegExp(__OWN__, "i");
  const out = [];
  let total = 0;
  for (const t of ["conference", "investor_day", "company_update_call"]) {
    let page = 1;
    while (page <= 8) {
      const r = await codemode.events_calendar({ eventType: t, startDate: "__START__", endDate: "__END__", page, pageSize: 1000 });
      total += r.meta.totalCount;
      for (const e of r.data) if (t !== "conference" || HOST.test(e.title || "") || OWN.test(e.title || "")) out.push([e.companyKey, e.displayNameEnglish, e.eventDate, e.eventDatetimeUtc, e.title, e.sector, e.eventStatus, t]);
      if (!r.meta.hasMore) break;
      page += 1;
    }
  }
  console.log(JSON.stringify({ start: "__START__", end: "__END__", total, cols: ["key", "name", "date", "utc", "title", "sector", "status", "type"], events: out }));
}
