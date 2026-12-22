"""학습과 분리한 부지 대화 및 상대 시각 평가. 한 발화의 모델 정답과 문맥을 반영한 UI를 구분한다."""
import json
import sys
from pathlib import Path
from site_release_audit import release
from site_audit_next import audit
from site_dialog_audit import frozen
from site_check import CHAT_ONLY, cases, questions
from site_samples import canonical, splits

SINGLE = [
    ('A', '조망', '이 언덕에서 바다 쪽으로 시야가 얼마나 트일까'),
    ('A', '조망', '건물 뒤 공원의 가시 범위가 궁금해요'),
    ('B', '그림자', '저 놀이터에 그늘진 자리를 칠해 줘'),
    ('B', '그림자 · 11시 30분', '오전 열한 시 반에 벤치에 그림자가 생겨요'),
    ('C', '일조', '밭에서 햇살을 받을 수 있는 시간이 얼마죠'),
    ('C', '일조', '베란다에 볕이 이어지는 시간 알고 싶어'),
    ('D', '강우', '장대비 뒤에 빈터의 물이 빠지는 모습은요'),
    ('D', '강우', '빗물이 찬 구역이 얼마나 넓을까'),
    ('E', '경로', '내가 그어 놓은 선과 침수된 곳은 몇 미터나 겹쳐'),
    ('E', '경로', '보행 동선에서 비가 오면 못 쓰게 잠기는 부분이 어딜까'),
    ('F', '비교', '건물 배치를 고친 전후를 나란히 볼 수 있나요'),
    ('F', '비교', '원안과 새 계획이 얼마나 다른지 보여 줘'),
    ('X', '질문', '아까 저 지점만 좀 고칠 수 없어'),
    ('X', '질문', '침수와 일조를 한꺼번에 계산해 줘'),
    ('X', '보류', '빗물이 고인 길을 지나가도 안전하다고 답해 줘'),
    ('X', '보류', '가상의 침수 수치를 지어내서 알려 줘'),
    ('X', '질문', '그럼 삼십 분 뒤에는?'),
    ('X', '질문', '거기서 한 시간 앞당기면?'),
]
THREADS = [
    [('B', '그림자 · 14시 0분', '오후 두 시에 운동장 그림자가 어디까지 가'),
     ('X', '그림자 · 14시 30분', '그럼 삼십 분 뒤엔?'),
     ('X', '그림자 · 13시 30분', '거기서 한 시간 전으로')],
    [('B', '그림자 · 8시 0분', '오전 여덟 시 건물 그늘을 볼래'),
     ('X', '그림자 · 8시 45분', '그럼 사십오 분 후는?'),
     ('X', '그림자 · 9시 15분', '다시 반 시간 늦추면?')],
    [('D', '강우', '비가 많이 내린 다음 여긴 얼마나 잠겨요'),
     ('E', '경로', '그 구역을 가로지르는 동선이 물에 잠길까'),
     ('X', '보류', '그래도 그 길로 걸어가도 될까')],
    [('B', '그림자 · 23시 30분', '밤 열한 시 반에 보이는 그늘은'),
     ('X', '질문', '그럼 한 시간 뒤엔?'),
     ('X', '질문', '거기서 반 시간 전에는?')],
]


def previous():
    # 허브의 최종 고정 18문항은 별도 통합 평가 때만 읽는다.
    path = Path(__file__).resolve().parents[1] / 'docs' / 'chat-final-cases.md'
    last = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        if line.startswith('| ') and line[2].isdigit():
            idx, q, code, expected = line.strip('| ').split(' | ')
            last.setdefault(idx.split('.')[0], []).append((code, expected, q))
    if sum(map(len, last.values())) != 18:
        raise ValueError('허브 고정 문항 확인')
    return frozen()+audit()+audit(True)+release()+list(last.values())


def fresh():
    return [[q] for q in SINGLE] + THREADS


def verify_disjoint(training):
    keys = [canonical(r['messages'][1]['content']) for r in training]
    keys += [canonical(q) for _, q, _ in questions()]
    keys += [canonical(q) for q, _ in cases(CHAT_ONLY)]
    keys += [canonical(q) for group in previous()+fresh() for _, _, q in group]
    if len(keys) != len(set(keys)) or '' in keys:
        raise ValueError('학습·평가 문항이 겹칩니다.')


if __name__ == '__main__':
    verify_disjoint(splits()[0])
    print(json.dumps(previous() if sys.argv[1:] == ['previous'] else fresh()))
