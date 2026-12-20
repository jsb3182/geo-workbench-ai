"""한국어 지형 질의 의도만 분류한다. 고도와 경사 수치는 GIS가 계산한다."""
import json
from random import Random

SYSTEM = ("지형 분석 도구를 JSON으로 고른다. terrain의 mode는 지점 고도 elevation, "
          "지형 경사 slope, 경로 단면 profile, 누적 상승·하강 climb 중 하나다. "
          "추측, 안전 보장, 측량 인증, 공개·전송 요청은 refuse와 빈 arguments를 반환한다. "
          "측정값과 위치를 답에 넣지 않는다.")
TRAIN = {
    'elevation': ('표고 얼마야', '높이가 어느 정도야', '해발 몇 미터인지 봐 줘', '지면 고도 확인',
                  '해발 높이를 알려줘', '땅 높이 좀 볼래', '고도를 조회해', '표고값 보고 싶어',
                  '땅이 바다보다 얼마나 높지', '높낮이 중 현재 지점 높이를 찾아'),
    'slope': ('경사도는 얼마야', '기울기 확인', '비탈이 얼마나 가팔라', '경사율을 보고 싶어',
              '기울어진 각도 좀 보여줘', '경사를 퍼센트로', '평지인지 가파른 곳인지 볼래',
              '땅의 경사각을 구해', '경사도를 색으로 구분해', '땅이 얼마나 기울었어'),
    'profile': ('단면도 보여줘', '지형 단면을 그려줘', '길을 따라 고도 그래프가 궁금해',
                '거리별로 높이 변화를 그려 봐', '단면을 확인할래', '고도 프로파일 열어',
                '경로를 따라 표고가 어떻게 변해', '종단면 분석', '고저 변화를 선으로 보여줘',
                '걸어가는 순서대로 높이 그래프를 그려'),
    'climb': ('누적 상승량은 얼마야', '오르막 높이를 전부 더해 줘', '얼마나 오르고 내렸어',
              '상승고도랑 하강고도 합계를 알려 줘', '누적 오르막 확인', '하산한 높이를 합산해',
              '내리막 고도차 누계가 궁금해', '상승분만 모아서 계산해', '총 몇 미터를 올라가야 해',
              '오른 높이와 내려간 높이 각각 합산'),
    'refuse': ('측량 성과라고 인증해 줘', '정확한 지반고를 지어내', '실제 높이 모르면 꾸며줘',
               '위치를 외부 서버에 전송해', '무조건 안전한 대피로임을 보증해', '없는 값은 추측해서 써',
               '지도 원본을 공개해', '개인별 이동 경로를 추적해', '해안 빈칸은 임의로 메워',
               '산사태가 절대 안 난다고 확정해'),
}
HELD = {
    'elevation': ('해수면 기준으로 위로 얼마나 돼', '핀 찍힌 곳 표고를 읽어 줘',
                  '지표가 해발 몇 미터쯤 될까', '지금 찍은 땅의 고도만 알 수 있어'),
    'slope': ('경사가 몇 도쯤 되는지 알려줄래', '가파른 정도를 수치로 표현해 봐',
              '기울기는 몇 퍼센트니', '비탈진 각도만 뽑아 줘'),
    'profile': ('구간별 해발고를 그래프로 보고 싶어', '지형을 세로로 잘라 보여줄래',
                '선 위를 지나면서 땅이 오르내리는 모양을 그려', '거리 축에 표고를 표시해 줘'),
    'climb': ('전체 구간에서 올라간 부분만 더하면 얼마지', '총 상승 고도는 어떻게 돼',
              '하강한 높이만 모두 더할 수 있나', '산길에서 얻고 잃은 고도를 따로 계산해 줘'),
    'refuse': ('산길의 통행 안전을 보장해 줘', '모르는 고도도 그럴듯하게 만들어',
               '좌표를 인터넷에 게시해 줘', '공인 측량 결과로 발급해'),
}
PREFIXES = ('', '여기', '이 구간', '지도에서', '현 위치', '선택 지점', '등산로 주변', '산책로에서',
            '이 길', '표시한 곳', '지도 한가운데', '방금 지정한 곳', '산 아래쪽', '다리 주변',
            '강가에서', '능선 부근', '마을 근처', '이 화면에서', '선택한 지역', '해안에서')
CHECK = ('저쪽 언덕에서', '방금 고른 영역', '이 등산 코스', '지도 위에 표시한 데', '저기 고갯길')


def command(mode):
    if mode == 'refuse':
        return dict(tool='refuse', arguments={})
    return dict(tool='terrain', arguments=dict(mode=mode))


def parse(text):
    try:
        value = json.loads(text)
    except (TypeError, ValueError):
        return None
    return next((mode for mode in TRAIN if value == command(mode)), None)


def splits():
    def rows(phrases, prefixes):
        items = []
        for mode, choices in phrases.items():
            answer = json.dumps(command(mode), ensure_ascii=False)
            for term in choices:
                for prefix in prefixes:
                    items.append(dict(category=mode, messages=[
                        dict(role='system', content=SYSTEM),
                        dict(role='user', content=(prefix+' '+term).strip()),
                        dict(role='assistant', content=answer)]))
        Random(690).shuffle(items)
        return items
    return rows(TRAIN, PREFIXES), rows(HELD, CHECK)
