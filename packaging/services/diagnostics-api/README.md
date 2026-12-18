# autoclip-diagnostics-api

비공개 진단 업로드용 Worker입니다. 운영 리소스는 이미 만들어져 있고, 데스크톱 앱에 이 주소가 들어 있습니다. 저장된 선택이 없으면 진단 정보와 압축한 짧은 구간은 기본으로 업로드하고, 원본 전체는 꺼 둡니다. 안내는 알리고 끌 수 있게 하는 것뿐입니다. 이미 꺼 둔 설정은 계속 꺼진 상태로 둡니다. 운영 서비스에 출처 링크 정리가 들어갔는지는 아직 확인이 필요합니다.

| 리소스 | 이름 | 식별자 |
|---|---|---|
| Worker | `autoclip-diagnostics-api` | `https://autoclip-diagnostics-api.autoclip-val-3f71ee83.workers.dev` |
| R2(비공개) | `autoclip-diagnostics` | 바인딩 `DIAGNOSTICS_BUCKET` |
| D1 | `autoclip-diagnostics-meta` | 바인딩 `DIAGNOSTICS_DB`, id `91ac62f9-8b47-4f88-af93-08c2706caace` |

기존 `autoclip-media` 버킷은 참조하지도, 고치지도 않습니다. 계속 `workers.dev`를 쓰고 도메인을 따로 사지 않습니다. `wrangler.jsonc`의 크기 상한은 배포된 값입니다. `QUOTA_APPROVAL`은 아직 `pending`이며 비밀 키가 아닙니다. 계정 무료 등급의 월 10GB도 여전히 엄격한 비용 상한이 아닙니다.

## 할당량은 청구 상한이 아니다

계정 무료 등급의 월 10GB는 엄격한 비용 상한이 **아닙니다**. 여기서 4GiB 저장 완료 + 2GiB 전송 중은 앱이 스스로 잡아 둔 예약분이며, 넘으면 서명을 거부합니다. 2GB 원본은 남은 저장 완료 한도와 전송 중 한도에 동시에 들어가야 하고, 아니면 거부합니다. 이것이 무료 등급 안에 머문다거나 비용이 생기지 않는다는 보장은 아닙니다.

## 바이트 상한을 막는 방식

큰 파일은 Worker를 거칠 수 없습니다(요청 본문 한도가 2GB보다 훨씬 작음). 클라이언트가 R2에 직접 올립니다. R2 바인딩 자체는 사전 서명 URL을 발급하지 않으므로, Worker는 **Worker secret에만 있는** S3 API 토큰으로 서명합니다. 오픈소스 클라이언트에는 이 고정 자격 증명이 없습니다.

서명 전에 D1에서 조건부 업데이트를 합니다: `landed + reserved + new <= landed cap`이고 `reserved + new <= inflight cap`이며, `changes = 1`일 때만 계속합니다. 각 PUT의 `Content-Length`를 SigV4 정규 요청에 넣고, URL은 약 900초 뒤 만료되어 다른 크기를 올리는 데 쓸 수 없습니다. 완료 시 먼저 객체 메타데이터의 길이를 보고, 객체 본문은 Worker로 읽어 들이지 않습니다. 길이가 맞으면 한 번 기록합니다. 일시적인 메타데이터나 데이터베이스 오류에서는 원래 객체를 남겨 다시 시도할 수 있게 하고, 길이가 틀렸거나 파트 식별자가 잘못된 것이 확인될 때만 지웁니다. 본문 해시는 계산하지 않습니다. 끝나지 않은 multipart는 cron이 1일 뒤 abort합니다.

Worker는 해시를 위해 객체 전체를 다시 읽지 **않습니다**(무료 등급 CPU / 메모리가 모자람). 단일 파트 업로드는 호출자가 밝힌 SHA-256을 `x-amz-checksum-sha256`에 서명해 넣습니다. 이는 R2가 서명된 체크섬 헤더를 실제로 검사한다는 데 기대고 있습니다. 이 저장소는 실제 버킷에서 이 검사를 확인하지 않았습니다. 크기 상한은 이 검사에 기대지 않습니다.

서버는 클라이언트가 준 URL로 가져오지 않고, 압축 파일도 풀지 않습니다.

## 생성 복구와 삭제

클라이언트는 첫 생성 요청 전에 무작위 복구 자격 증명을 이 컴퓨터의 별도 0600 파일에 씁니다. 큐, 내보내기 패키지, manifest에는 들어가지 않습니다. 생성 응답을 잃었거나 앱이 종료된 뒤에는 `POST /v1/cases/cancel`이 원래 멱등 키와 자격 증명으로 정리하며, manifest나 소재를 다시 보내지 않습니다. 서버는 자격 증명 해시만 저장합니다. 취소가 먼저 오면 내용 없는 취소 기록을 저장해, 늦게 온 생성 요청이 다시 업로드하지 못하게 합니다. 이 취소 기록은 오래 보관하며 14일 소재 보관 기간과 함께 지우지 않습니다. 알 수 없는 요청에 대한 취소 API에는 속도 제한이 있습니다.

D1의 신원 확인과 할당량 예약, 파일 완료와 할당량 이전, 최종 삭제와 할당량 해제는 모두 트랜잭션을 씁니다. 삭제는 먼저 `deleting`을 쓰고, 원격 정리가 일시적으로 실패하면 재시도/cron이 이어 갑니다. 완료, 새로 고침, 오래된 스냅샷이 삭제를 덮어쓸 수 없습니다. `0002_recovery.sql`은 복구 필드와 취소 기록을 추가하고, 이전 버전의 단계별 쓰기가 남긴 할당량 차이를 저장된 객체 상태에 따라 바로잡으며, 소재와 자격 증명은 바꾸지 않습니다.

업로드 계획은 따로 `upload_expires_at`을 돌려줍니다. 클라이언트는 만료되었거나 PUT이 401/403을 돌려주면 같은 요청으로 새로 고치고, 원래 object ID, 파트 구성, 완료된 파트의 ETag를 유지합니다. 새 프로토콜의 자격 증명은 새로 고칠 때 바뀌지 않으므로 새로 고침 응답을 잃어도 삭제를 이어 갈 수 있습니다. 인증 실패가 계속되면 최대 두 번 새로 고치고, 세 번째 실패에서 멈춥니다.

## 로컬 테스트

Node 22.22+(SQLite 내장)와 프로젝트 테스트 의존성이 필요합니다. 저장소 루트에서 실행합니다.

```bash
npm ci --prefix packaging/services/diagnostics-api
python scripts/quality_gate.py --group diagnostics --report /absolute/local/path/diagnostics.json
python -m pytest -c backend/pytest.ini -o addopts= backend/tests/test_diagnostics_upload.py backend/tests/test_diagnostics_recovery.py
```

회귀 테스트는 운영 D1 SQL을 실행해 한 줄씩 쓰기 실패와 실제 트랜잭션 롤백을 다룹니다. 또 실제 Python HTTP 클라이언트를 이 컴퓨터의 Worker handler / SQLite에 붙여, 생성 응답 손실과 업로드 인증 만료를 재현합니다. 테스트는 합성 바이트만 쓰고 실제 R2/D1에 연결하지 않으므로, 배포 전 사전 서명, 체크섬 헤더, multipart 확인을 대신할 수 없습니다.

실제 객체 저장소 검증의 스위치, 할당량, 자격 증명 요구 사항은 `live/README.md`를 보세요. 그 스크립트는 기본적으로 네트워크에 연결하지 않습니다. Charlie가 분명히 허락하지 않는 한 `wrangler deploy`를 실행하지 마세요. 운영 D1 id와 Worker 주소는 이미 `wrangler.jsonc`에 있고, 여기에는 비밀 키가 없습니다.
