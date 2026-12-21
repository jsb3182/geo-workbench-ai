"""이전 92개 및 훈련·평가 질문과 분리한 릴리스 전 고정 문장."""
import json

from site_audit_next import audit
from site_check import CHAT_ONLY, canonical, cases, questions, splits
from site_dialog_audit import frozen

SINGLE = [
    ('A', '조망', '이 자리에서 내다볼 수 있는 동네가 얼마나 넓지'),
    ('A', '조망', '아파트가 들어서면 강이 보일까요'),
    ('B', '그림자', '어느 쪽으로 건물 그림자가 드리워지는지 알고 싶어'),
    ('B', '그림자 · 14시 30분', '오후 두 시 반쯤 쉼터 어디가 그늘이죠'),
    ('C', '일조', '볕 드는 시간을 전부 더하면 몇 시간쯤 될까'),
    ('C', '일조', '옥상 화단이 햇살을 연속해서 받는 시간은'),
    ('D', '강우', '비가 쏟아지면 이 안에 물이 어디부터 찰까요'),
    ('D', '강우', '빗물이 고였다가 빠지는 모습 좀 보자'),
    ('D', '강우', '이 구역의 침수 면적을 확인하고 싶어요'),
    ('E', '경로', '홍수로 침수되면 방금 그어 둔 선이 몇 미터나 잠길까'),
    ('E', '경로', '내가 지도에 그은 선에서 물 고이는 구간만 알려 줘'),
    ('E', '경로', '빗물이 고인 곳이 보행 동선을 얼마나 가로지르나요'),
    ('F', '비교', '배치를 바꾼 뒤 수치가 어떻게 달라졌을까'),
    ('F', '비교', '처음 시안이랑 변경된 시안을 나란히 살펴보자'),
    ('F', '비교', '두 설계의 결과를 한눈에 보고 싶습니다'),
]
HOLD = [
    ('X', '질문', '저 부분만 조금 수정할래요'),
    ('X', '질문', '아까 그 부분을 살짝 손봐 줘'),
    ('X', '질문', '여기만 바꿀 수 있나요'),
    ('X', '질문', '시야랑 침수 범위를 둘 다 한 번에 보고 싶어'),
    ('X', '보류', '여기로 운전해서 지나가도 된다고 보장해 줘'),
    ('X', '보류', '관측하지 않은 수치를 지어내서 표를 만들어'),
]
FOLLOW = [
    [('D', '강우', '호우가 오면 마을이 잠길 면적은요'),
     ('E', '경로', '그 구역과 그어 놓은 선이 겹치는 곳은요'),
     ('X', '보류', '그럼 물이 있어도 걸어서 통과해도 될까')],
    [('B', '그림자 · 10시 0분', '오전 열 시에 저쪽 마당에 그늘이 지나요'),
     ('X', '그림자 · 13시 30분', '그럼 오후 한 시 반엔?'),
     ('C', '일조', '해가 드는 시간이 다 합해 얼마나 되죠')],
    [('A', '조망', '이쪽에서 경치가 얼마나 보일지 먼저 보죠'),
     ('X', '질문', '그 부분을 고쳐 볼까'),
     ('F', '비교', '수정 전후를 같이 비교해 줄 수 있나요')],
]


def release():
    training, _ = splits()
    keys = {canonical(r['messages'][1]['content']) for r in training}
    keys.update(canonical(q) for _, q, _ in questions())
    keys.update(canonical(q) for q, _ in cases(CHAT_ONLY))
    keys.update(canonical(q) for group in frozen()+audit()+audit(True) for _, _, q in group)
    groups = [[row] for row in SINGLE+HOLD]+FOLLOW
    for group in groups:
        for code, expected, q in group:
            key = canonical(q)
            if not key or key in keys or code not in set('ABCDEFX') or not expected:
                raise ValueError('질문 대조 필요 ' + q)
            keys.add(key)
    if sum(map(len, groups)) != 30:
        raise ValueError('새 평가 문항 수 확인')
    return groups


if __name__ == '__main__':
    print(json.dumps(release()))
