# 매월 점검 순서

목적: 지난번 점검 뒤에 바뀐 상위법과 자치법규만 골라, 인용이 어긋난 곳을 찾아 화면 자료를 고친다.
조문은 모두 법령 MCP(`korean-law`, 자료는 법제처 국가법령정보)로 받는다. 깃허브 사본(legalize-kr)은 쓰지 않는다.

- 폴더: `C:\work\jbe-ordinance-check`
- 기준표: `analysis/monthly/baseline.json`(자치법규·인용·법령 판본), `articles.json`(인용한 조문의 현행 본문)
- 도구: `analysis/monthly/check.py`(표준 라이브러리만 사용)
- 화면 자료: `src/data/issues.json`, 기준일과 건수: `src/types.ts`의 `AS_OF`

작업 폴더 `W`는 `~/w`처럼 저장소 밖에 만든다. MCP 응답은 `_save_result_to_file: true`로 받아 파일 그대로 아래 폴더에 복사한다.

## 1. 자치법규 목록 (사용자 PC에서)

```
python3 check.py ordlist W
python3 check.py ords W
```

새로 생긴 것과 개정된 것은 `execute_tool(get_ordinance, {id: MST, full: true})`로 본문을 받아 `W/r_ord/<MST>.txt`로 저장한다.
없어진 것은 폐지인지 제명 변경인지 `search_ordinance`로 확인한다.

## 2. 법령 현행 확인

```
python3 check.py plan W
```

`W/plan/bulk_*.json`을 하나씩 `execute_tool(search_law_bulk, …)`에 넣고 응답을 `W/r_bulk`에 모은다.
응답이 짧아 대화에 그대로 나오면 그 글을 파일로 저장한다. 그다음:

```
python3 check.py changed W
```

"확인 못 한 법령"이 없어질 때까지 그 법령만 다시 조회한다. 끝까지 안 나오면 폐지·제명 변경을 `search_law`로 확인한다.

## 3. 바뀐 조문 비교

`W/plan/now_*.json`의 응답은 `W/r_now`에, `W/plan/up_*.json`의 응답은 `W/r_up`에 넣는다(`execute_tool(get_batch_articles, …)`).

```
python3 check.py extract W     # 새·개정 자치법규가 있을 때. add_*.json 응답은 W/r_add
python3 check.py compare W
```

"응답에 없는 조문"은 다시 조회해도 없을 때만 삭제로 본다. 5만 자 근처 응답은 잘린 것이니 나눠 받는다.
새·개정 자치법규의 인용은 비교할 옛 상태가 없으므로, 조문을 직접 읽어 인용 문맥과 맞는지 본다.

## 4. 판정

후보마다 자치법규 문구와 현행 조문을 나란히 읽고 정한다.

- 조·항·호가 옮겨졌거나 삭제됐고 자치법규 문맥이 옛 내용을 가리킴 → **정비 필요**
- 같은 사정인데 시행일이 아직 → **시행 전 정비**. 시행일이 지나면 정비 필요로 바꾼다
- 법령명 오기, 부처명·용어만 바뀜 → **표기 정비**
- 자리는 그대로이고 문장만 다듬어짐 → 올리지 않음
- 확신이 서지 않으면 올리지 않고 보고에 "확인 필요"로 적는다

이미 실린 항목도 다시 본다. 자치법규가 개정돼 고쳐졌으면 지우고, 바꿀 조문이 또 옮겨졌으면 고친다.
근거의 개정일은 조문의 개정 표시나 `get_law_history`에서 확인한 것만 쓴다.

## 5. 반영

1. `src/data/issues.json`을 고친다(항목 모양은 `src/types.ts`의 `Issue`).
2. `python3 check.py accept W YYYY-MM-DD` → 출력된 건수로 `AS_OF`를 고친다.
3. `npx tsc --noEmit`과 `npx vite build --outDir /tmp/dist --emptyOutDir`로 확인한다.
4. 바뀐 것이 없어도 기준일은 고친다. 다만 중간에 막힌 단계가 있으면 기준일을 고치지 말고 `accept`도 하지 않는다.

git 커밋과 푸시는 하지 않는다. 사용자가 직접 한다.

## 6. 보고

- 새로 정비할 자치법규: 부서, 자치법규, 조, 지금 인용 → 바꿀 인용, 근거
- 해결돼 빠진 항목
- 곧 시행돼 구분이 바뀔 항목
- 확인 필요 항목, 이번에 확인하지 못한 것
- 푸시 명령

## 보지 못하는 것

행정규칙(고시·훈령·예규)과 도 조례 인용, 자치법규 별표·서식 안의 인용, 새로 생긴 조례 위임을 아직 만들지 않은 경우.
