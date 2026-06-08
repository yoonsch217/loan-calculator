import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from datetime import date
from dateutil.relativedelta import relativedelta

st.set_page_config(page_title="차용증 상환 계산기", page_icon="💰", layout="wide")
st.title("💰 차용증 상환 계산기")
st.caption("단리 기준 월별 상환 계획 및 세무 리스크 검증")

# ── 숫자 포맷 헬퍼 ────────────────────────────────────────────────
def fmt_krw(n):
    return f"{int(n):,}"

def fmt_man(n):
    return f"{round(n / 10000):,}만원"

# ── 사이드바 ──────────────────────────────────────────────────────
with st.sidebar:
    st.header("기본 설정")

    principal_man = st.number_input(
        "대출 원금 (만원)",
        min_value=100,
        max_value=200_000,
        value=40_000,
        step=500,
        help="예: 4억 = 40,000만원",
    )
    principal = principal_man * 10_000

    annual_rate = st.number_input(
        "연 이율 (%)",
        min_value=0.1,
        max_value=30.0,
        value=4.6,
        step=0.1,
        format="%.1f",
    )

    start_date = st.date_input("대출 실행일", value=date(2026, 7, 1))

    payment_man = st.number_input(
        "월 납입액 (만원)",
        min_value=1,
        max_value=10_000,
        value=300,
        step=10,
        help="예: 300만원 = 300",
    )
    max_payment = payment_man * 10_000

    max_months = st.slider("최대 상환 기간 (개월)", min_value=6, max_value=120, value=60, step=6)

    st.caption(f"원금 {fmt_krw(principal)}원 / 월 납입 {fmt_krw(max_payment)}원")

    st.divider()
    st.header("중도상환 설정")

    if "prepayments" not in st.session_state:
        st.session_state.prepayments = [
            {"date": date(2027, 2, 1), "amount_man": 5_000},
            {"date": date(2028, 2, 1), "amount_man": 15_000},
            {"date": date(2029, 2, 1), "amount_man": 15_000},
        ]

    for i, pp in enumerate(st.session_state.prepayments):
        st.markdown(f"**중도상환 {i+1}**")
        c1, c2 = st.columns([3, 1])
        with c1:
            pp["date"] = st.date_input("날짜", value=pp["date"], key=f"pp_date_{i}", label_visibility="collapsed")
            pp["amount_man"] = st.number_input(
                "금액 (만원)", min_value=1, max_value=int(principal_man),
                value=min(int(pp["amount_man"]), int(principal_man)), step=500,
                key=f"pp_amt_{i}", label_visibility="collapsed",
                help="예: 5,000만원 = 5000"
            )
        with c2:
            st.write("")
            if st.button("삭제", key=f"del_{i}"):
                st.session_state.prepayments.pop(i)
                st.rerun()
        st.caption(f"= {fmt_krw(pp['amount_man'] * 10_000)}원")

    if st.button("➕ 중도상환 추가"):
        last = st.session_state.prepayments[-1]["date"] if st.session_state.prepayments else start_date
        st.session_state.prepayments.append({
            "date": last.replace(day=1) + relativedelta(months=12),
            "amount_man": 1_000,
        })
        st.rerun()

# ── 계산 ──────────────────────────────────────────────────────────
monthly_rate = annual_rate / 100 / 12
EXEMPT_LIMIT = 10_000_000

prepayment_map = {}
for pp in st.session_state.prepayments:
    k = (pp["date"].year, pp["date"].month)
    prepayment_map[k] = prepayment_map.get(k, 0) + pp["amount_man"] * 10_000

balance = float(principal)
cum_unpaid = 0.0
total_interest = 0.0
total_paid = 0.0
rows = []
cur = date(start_date.year, start_date.month, 1)

for _ in range(max_months):
    if balance < 1:
        break

    interest_due = balance * monthly_rate

    # ── BUG FIX: 미납 이자 계산 ──────────────────────────────────
    # 월 납입액이 이자보다 적으면 이자 일부 미납 발생
    actual_interest_paid = min(max_payment, interest_due)
    unpaid = interest_due - actual_interest_paid
    # 이자 납입 후 남은 금액으로 원금 상환
    principal_part = max(0.0, min(max_payment - actual_interest_paid, balance))
    payment = actual_interest_paid + principal_part
    # ─────────────────────────────────────────────────────────────

    cum_unpaid += unpaid
    total_interest += interest_due
    total_paid += payment
    balance -= principal_part

    prepay = min(prepayment_map.get((cur.year, cur.month), 0), balance)
    if prepay > 0:
        balance -= prepay
        total_paid += prepay

    risk = "✅ 정상"
    if unpaid > 0:
        risk = "⚠️ 주의" if cum_unpaid < EXEMPT_LIMIT else "🚨 과세 위험"

    rows.append({
        "연월": f"{cur.year}년 {cur.month}월",
        "월 납입액": round(payment),
        "중도상환": round(prepay) if prepay > 0 else 0,
        "필요 이자": round(interest_due),
        "원금 상환분": round(principal_part),
        "이자 미납": round(unpaid) if unpaid > 0 else 0,
        "누적 미납 이자": round(cum_unpaid),
        "잔여 원금": round(balance),
        "상태": risk,
    })

    if balance < 1:
        break

    cur += relativedelta(months=1)

df = pd.DataFrame(rows)
final_balance = rows[-1]["잔여 원금"] if rows else 0
total_unpaid = df["이자 미납"].sum()
first_interest = rows[0]["필요 이자"] if rows else 0

# ── 요약 ──────────────────────────────────────────────────────────
st.subheader("📊 상환 요약")
c1, c2, c3, c4 = st.columns(4)
c1.metric("총 상환 기간", f"{len(df)}개월")
c2.metric("총 납입 이자", fmt_man(total_interest))
c3.metric("총 납입액", fmt_man(total_paid))
risk_label = "없음" if total_unpaid == 0 and final_balance < 1 else \
             ("잔여원금 미상환" if final_balance >= 1 else ("주의" if total_unpaid < EXEMPT_LIMIT else "과세 위험"))
c4.metric("리스크", risk_label,
          f"미납이자 {fmt_krw(total_unpaid)}원" if total_unpaid else (f"잔여 {fmt_man(final_balance)}" if final_balance >= 1 else ""),
          delta_color="inverse")

# ── 알림 ──────────────────────────────────────────────────────────
if final_balance >= 1:
    st.error(f"🚨 설정한 기간({max_months}개월) 내에 상환이 완료되지 않아요. 잔여 원금 {fmt_krw(final_balance)}원이 남습니다. 월 납입액을 높이거나 상환 기간을 늘려주세요.")
elif total_unpaid >= EXEMPT_LIMIT:
    st.error(f"🚨 누적 미납 이자({fmt_krw(total_unpaid)}원)가 1,000만원을 초과했어요. 증여세 과세 대상입니다.")
elif total_unpaid > 0:
    st.warning(f"⚠️ 미납 이자({fmt_krw(total_unpaid)}원)가 있지만 1,000만원 미만으로 현재는 비과세 범위예요.")
else:
    st.success("✅ 이자를 전액 납입하는 계획이에요. 세무상 차용 거래로 인정받을 가능성이 높습니다.")

# ── 차트 ──────────────────────────────────────────────────────────
st.subheader("📈 잔여 원금 추이")

labels = df["연월"].tolist()

fig = go.Figure()
fig.add_trace(go.Scatter(
    x=labels, y=df["잔여 원금"].tolist(),
    name="잔여 원금", mode="lines+markers",
    line=dict(color="#185FA5", width=2),
    marker=dict(size=4),
    hovertemplate="%{x}<br>잔여 원금: %{y:,}원<extra></extra>",
))
fig.add_trace(go.Scatter(
    x=labels, y=df["누적 미납 이자"].tolist(),
    name="누적 미납 이자", mode="lines+markers",
    line=dict(color="#0F6E56", width=2, dash="dot"),
    marker=dict(size=4),
    hovertemplate="%{x}<br>누적 미납 이자: %{y:,}원<extra></extra>",
))
fig.update_layout(
    height=320,
    margin=dict(l=0, r=0, t=10, b=0),
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
    xaxis=dict(tickangle=-30, nticks=10),
    yaxis=dict(tickformat=",d", ticksuffix="원"),
    plot_bgcolor="rgba(0,0,0,0)",
    paper_bgcolor="rgba(0,0,0,0)",
    hovermode="x unified",
)
fig.update_xaxes(showgrid=False)
fig.update_yaxes(gridcolor="rgba(0,0,0,0.06)")
st.plotly_chart(fig, use_container_width=True)

# ── 테이블 ────────────────────────────────────────────────────────
st.subheader("📋 월별 상환 내역")

num_cols = ["월 납입액", "중도상환", "필요 이자", "원금 상환분", "이자 미납", "누적 미납 이자", "잔여 원금"]

styled = df.style.format(
    {col: (lambda x: f"{x:,}" if x > 0 else "-") for col in num_cols}
)

st.dataframe(styled, width="stretch", hide_index=True, height=500)

# ── CSV ───────────────────────────────────────────────────────────
csv = df.to_csv(index=False, encoding="utf-8-sig")
st.download_button("⬇️ 엑셀용 CSV 다운로드", csv, "상환계획표.csv", "text/csv")

st.divider()
st.caption("단리 기준 계산 | 이자 미납 연간 1,000만원 초과 시 증여세 과세 대상 (상속세 및 증여세법 제41조의4)")
