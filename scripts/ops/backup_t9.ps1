# Chiip 전체 백업 → 포터블 SSD T9 (E:) (마스터 지시 2026-12-06 "포터블 SSD인 T9 (E:)에 백업해놔라")
# 대상: 저장소 전체(.git·미커밋·수집 원문 포함), D:\local-only(키·봉인 — 물리 드라이브라 허용, 드라이브 분실 주의),
#       Claude 예약 작업 지시문, 에이전트 메모리. 같은 명령을 다시 돌리면 바뀐 파일만 갱신한다(/MIR — 대상 쪽의 원본에 없는 파일만 정리, 원본은 건드리지 않음).
# 사용: powershell -ExecutionPolicy Bypass -File scripts\ops\backup_t9.ps1
$dst = "E:\chiip-backup"
if (-not (Test-Path "E:\")) { Write-Output "E: 드라이브 없음 — T9를 연결하세요"; exit 1 }
New-Item -ItemType Directory -Force $dst | Out-Null
$jobs = @(
  @("$env:USERPROFILE\chiip", "$dst\chiip"),
  @("D:\local-only", "$dst\local-only"),
  @("$env:USERPROFILE\.claude\scheduled-tasks", "$dst\claude\scheduled-tasks"),
  @("$env:USERPROFILE\.claude\projects\C--Users----chiip\memory", "$dst\claude\memory")
)
foreach ($j in $jobs) {
  robocopy $j[0] $j[1] /MIR /R:1 /W:1 /XJ /NFL /NDL /NP /LOG+:"$dst\backup.log" | Out-Null
  Write-Output ("{0} → {1} : robocopy 코드 {2}" -f $j[0], $j[1], $LASTEXITCODE)
}
Set-Content -Path "$dst\LAST_BACKUP.txt" -Value (Get-Date -Format "yyyy-MM-dd HH:mm:ss K") -Encoding utf8
Write-Output "완료 $(Get-Date)"
