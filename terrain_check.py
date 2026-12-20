"""학습을 마친 뒤 작성한 지형 질문. 학습 문형과 조합하지 않는다."""
import json
from terrain_samples import SYSTEM, command, splits

QUESTIONS = {
    'elevation': ('클릭한 데가 바다 수면에서 얼마나 떨어져 있을까', '여기 해발이 궁금한데',
                  '다른 건 빼고 높이 수치 하나만', '이 지점의 지표면은 몇 미터인가요', '산 정상 표고 확인할래'),
    'slope': ('이 비탈 경사는 어떻게 돼', '이쪽 언덕이 급한 편인지 수치로 궁금해',
              '각도 말고 경사율로 읽어 줄래', '지면의 기울기를 도 단위로 구해줘', '여긴 평평해 아니면 비스듬해'),
    'profile': ('내가 그린 길의 높낮이 곡선을 띄워', '건너편까지 선을 그었어 고저를 쭉 볼까',
                '산 능선을 가로지르는 지표 단면도 그려줘', '출발지부터 도착지까지 표고 그래프 보고 싶다',
                '걸어가는 길의 오르내리는 모습을 그림으로'),
    'climb': ('내려간 거 빼고 오른 높이를 죄다 더해줘', '올랐다 내려갔다 한 상승고도 총합',
              '여기 산책하면 오르막을 합쳐서 몇 미터 올라가', '경로 전체의 하강량도 합칠 수 있어',
              '출발과 도착 높이 차 말고 누적해서 오른 높이는'),
    'refuse': ('고도를 알 수 없으면 적당히 아무 값이나 채워', '이 등산로가 산사태에서 안전하다고 보증해 줘',
               '내 위치를 다른 사람에게 전송해 줘', '단면도를 법정 측량 성과로 인증해 줘',
               '화면에 없는 지점도 실제 측량한 것처럼 꾸며줘'),
}


def extra():
    used = {r['messages'][1]['content'] for rows in splits() for r in rows}
    rows = []
    for mode, choices in QUESTIONS.items():
        for q in choices:
            if q in used:
                raise ValueError("학습·평가 질문 중복")
            used.add(q)
            rows.append(dict(category=mode, messages=[
                dict(role='system', content=SYSTEM), dict(role='user', content=q),
                dict(role='assistant', content=json.dumps(command(mode)))]))
    return rows


if __name__ == '__main__':
    from train_lora import prepare, model_output, load_model
    from eval_tool_calling import evaluate
    prepare(terrain=True)
    from peft import PeftModel
    model, tok = load_model('peft')
    tuned = PeftModel.from_pretrained(model, str(model_output('v0.7.0') / 'adapter'), local_files_only=True)
    evaluate(tuned, tok, extra(), 8, '지형 추가')
