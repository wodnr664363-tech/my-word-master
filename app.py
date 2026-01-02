import streamlit as st
import pandas as pd
import datetime
from datetime import timedelta
import random
import time
import gspread
from oauth2client.service_account import ServiceAccountCredentials
import streamlit.components.v1 as components

# --- 1. 기본 페이지 설정 ---
st.set_page_config(page_title="나만의 AI 단어장 (Cloud)", page_icon="🧠", layout="wide")
st.title("🧠 나만의 스마트 AI 단어장 (Anywhere)")

# --- 2. 구글 시트 연결 설정 ---
# Streamlit Cloud의 Secrets에서 키 정보를 가져옵니다.
def get_gsheet_connection():
    scope = ['https://spreadsheets.google.com/feeds', 'https://www.googleapis.com/auth/drive']
    # st.secrets에 저장된 정보를 사용
    creds = ServiceAccountCredentials.from_json_keyfile_dict(st.secrets["gcp_service_account"], scope)
    client = gspread.authorize(creds)
    # 구글 시트 이름으로 열기 (반드시 공유가 되어 있어야 함)
    sh = client.open("단어장데이터") 
    return sh

# 시트에서 데이터 가져오기 (캐시 사용으로 속도 향상)
# ttl=0 이면 항상 새로고침 (실시간성 중요)
@st.cache_data(ttl=10) 
def load_data_from_sheet(sheet_name):
    try:
        sh = get_gsheet_connection()
        worksheet = sh.worksheet(sheet_name)
        data = worksheet.get_all_records()
        return pd.DataFrame(data)
    except Exception as e:
        return pd.DataFrame()

# 데이터 저장하기 (행 추가)
def append_row_to_sheet(sheet_name, row_data):
    sh = get_gsheet_connection()
    worksheet = sh.worksheet(sheet_name)
    worksheet.append_row(row_data)

# 데이터 업데이트 (study_state용 - 덮어쓰기 로직이 복잡하여 단순화: 기록만 history에 쌓고 상태는 메모리에서 계산하거나 매번 읽음)
# 구글 시트는 DB처럼 update가 빠르지 않으므로, 여기서는 'history'를 기반으로 상태를 계산하는 방식을 추천하지만,
# 기존 로직 유지를 위해 cell update 방식을 씁니다. (속도가 조금 느릴 수 있음)
def update_study_state_sheet(q_text, is_correct):
    sh = get_gsheet_connection()
    ws = sh.worksheet("study_state")
    
    # 1. 현재 상태 읽기
    records = ws.get_all_records()
    df = pd.DataFrame(records)
    
    now = datetime.datetime.now()
    now_str = now.strftime("%Y-%m-%d %H:%M:%S")
    
    new_streak = 0
    new_wrong = 0
    
    # 기존 데이터가 있는지 확인
    row_idx = -1
    if not df.empty and 'question' in df.columns:
        match = df[df['question'] == q_text]
        if not match.empty:
            row_idx = match.index[0] + 2 # 헤더(1) + 0-index(1)
            cur_streak = int(match.iloc[0]['streak'])
            cur_wrong = int(match.iloc[0]['wrong_count'])
        else:
            cur_streak, cur_wrong = 0, 0
    else:
        cur_streak, cur_wrong = 0, 0

    # 로직 계산
    if is_correct:
        new_streak = cur_streak + 1
        new_wrong = cur_wrong
        delta = 1 if new_streak == 1 else (3 if new_streak == 2 else (7 if new_streak >=3 else 0))
        next_rv = now + timedelta(days=delta)
    else:
        new_streak = 0
        new_wrong = cur_wrong + 1
        next_rv = now
    
    next_rv_str = next_rv.strftime("%Y-%m-%d %H:%M:%S")
    last_res = 1 if is_correct else 0
    
    # 업데이트 또는 추가
    if row_idx != -1:
        # 셀 업데이트 (행, 열, 값)
        ws.update_cell(row_idx, 2, new_streak)     # streak
        ws.update_cell(row_idx, 3, new_wrong)      # wrong_count
        ws.update_cell(row_idx, 4, now_str)        # last_solved
        ws.update_cell(row_idx, 5, next_rv_str)    # next_review
        ws.update_cell(row_idx, 6, last_res)       # last_result
    else:
        # 헤더: question, streak, wrong_count, last_solved, next_review, last_result
        if len(records) == 0: # 헤더가 없으면 추가
             ws.append_row(["question", "streak", "wrong_count", "last_solved", "next_review", "last_result"])
        ws.append_row([q_text, new_streak, new_wrong, now_str, next_rv_str, last_res])

def save_history_sheet(q_row, user_choice, is_correct):
    sh = get_gsheet_connection()
    ws = sh.worksheet("history")
    
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    # 헤더: date, question, user_choice, is_correct, explanation
    if len(ws.get_all_values()) == 0:
        ws.append_row(["date", "question", "user_choice", "is_correct", "explanation"])
        
    ws.append_row([now_str, q_row['question'], user_choice, 1 if is_correct else 0, q_row['explanation']])
    
    # 상태 업데이트
    update_study_state_sheet(q_row['question'], is_correct)
    # 캐시 무효화 (다음 로드 때 반영되도록)
    st.cache_data.clear()

# 파일 업로드 -> 구글 시트 'questions' 탭에 추가
def upload_file_to_sheet(uploaded_file, filename):
    try:
        if uploaded_file.name.endswith('.csv'):
            df = pd.read_csv(uploaded_file)
        else:
            df = pd.read_excel(uploaded_file)
            
        df.columns = [col.strip() for col in df.columns]
        
        sh = get_gsheet_connection()
        ws = sh.worksheet("questions")
        
        # 헤더 확인 및 추가
        existing = ws.get_all_values()
        if not existing:
            ws.append_row(["question", "option1", "option2", "option3", "option4", "answer", "explanation", "source_file", "additional_info"])
        
        rows_to_add = []
        
        # 데이터 정제
        if all(col in df.columns for col in ['질문', '보기1', '보기2', '보기3', '보기4', '정답']):
            for _, row in df.iterrows():
                expl = row['해설'] if '해설' in df.columns else ""
                add_info = str(row['추가사항']) if '추가사항' in df.columns and pd.notna(row['추가사항']) else ""
                rows_to_add.append([row['질문'], row['보기1'], row['보기2'], row['보기3'], row['보기4'], int(row['정답']), expl, filename, add_info])
                
        elif '문제' in df.columns and '정답' in df.columns:
            all_answers = df['정답'].dropna().unique().tolist()
            for _, row in df.iterrows():
                q_text = row['문제']; a_text = row['정답']
                add_info = str(row['추가사항']) if '추가사항' in df.columns and pd.notna(row['추가사항']) else ""
                
                wrong = [x for x in all_answers if x != a_text]
                wrong_samples = random.sample(wrong, 3) if len(wrong) >=3 else [a_text]*3
                opts = wrong_samples + [a_text]; random.shuffle(opts)
                ans_idx = opts.index(a_text) + 1
                
                rows_to_add.append([q_text, opts[0], opts[1], opts[2], opts[3], ans_idx, f"정답: {a_text}", filename, add_info])
        
        if rows_to_add:
            ws.append_rows(rows_to_add)
            st.success(f"{len(rows_to_add)}개 단어 업로드 완료! (구글 시트 저장됨)")
            st.cache_data.clear()
        else:
            st.warning("형식에 맞는 데이터가 없습니다.")
            
    except Exception as e:
        st.error(f"업로드 중 오류 발생: {e}")

# --- 3. 데이터 로드 함수들 (구글 시트 버전) ---
def get_all_questions_df():
    return load_data_from_sheet("questions")

def get_study_state_df():
    return load_data_from_sheet("study_state")

def get_merged_data():
    q_df = get_all_questions_df()
    s_df = get_study_state_df()
    
    if q_df.empty: return pd.DataFrame()
    if s_df.empty: 
        q_df['last_result'] = None
        q_df['next_review'] = None
        q_df['streak'] = 0
        q_df['wrong_count'] = 0
        return q_df
        
    # merge
    merged = pd.merge(q_df, s_df, on='question', how='left')
    return merged

# --- 4. 사이드바 ---
st.sidebar.header("☁️ 클라우드 설정")
with st.sidebar.expander("➕ 새 단어장 업로드", expanded=False):
    up_file = st.file_uploader("파일 업로드 (xlsx/csv)", type=['xlsx', 'csv'])
    name = st.text_input("저장할 이름 (예: Day 1.xlsx)")
    if st.button("업로드 및 저장"):
        if up_file and name:
            upload_file_to_sheet(up_file, name)

st.sidebar.divider()
mode = st.sidebar.radio("메뉴 이동", ["🏠 홈 (단어장 선택)", "🎲 랜덤 테스트", "🧠 오답/스마트 복습", "📊 현황판", "📖 전체 보기"])

# --- 5. 메인 로직 ---
if 'quiz_list' not in st.session_state: st.session_state['quiz_list'] = []
if 'idx' not in st.session_state: st.session_state['idx'] = 0
if 'is_running' not in st.session_state: st.session_state['is_running'] = False
if 'user_answers' not in st.session_state: st.session_state['user_answers'] = {}

# (A) 홈
if mode == "🏠 홈 (단어장 선택)":
    st.header("📂 클라우드 단어장")
    
    df = get_merged_data()
    if df.empty:
        st.info("구글 시트에 데이터가 없습니다. 사이드바에서 파일을 업로드해주세요.")
    else:
        # 스마트 복습 카운트
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if 'next_review' in df.columns:
            review_cnt = len(df[df['next_review'] <= now_str])
            if review_cnt > 0: st.info(f"📢 **스마트 복습 가능!** ({review_cnt}개)")
            else: st.success("✨ 복습할 단어가 없습니다.")
        
        # 파일별 필터링
        if 'source_file' in df.columns:
            file_list = df['source_file'].unique().tolist()
            st.subheader("학습할 단어장 선택")
            
            selected_files = []
            col_check, col_btn = st.columns([1,1])
            
            with col_check:
                for f in file_list:
                    if st.checkbox(f"📄 {f}", key=f"chk_{f}"): selected_files.append(f)
                if st.button("✅ 선택한 것만 학습하기"):
                    if selected_files:
                        st.session_state['target_df'] = df[df['source_file'].isin(selected_files)]
                        st.success(f"{len(st.session_state['target_df'])}개 로드 완료!")
                    else: st.warning("선택된 파일이 없습니다.")
            
            with col_btn:
                st.write("빠른 실행")
                for f in file_list:
                    if st.button(f"📂 {f} 바로 시작"):
                        st.session_state['target_df'] = df[df['source_file'] == f]
                        st.success(f"{f} 로드 완료!")

# (B) 전체 보기
elif mode == "📖 전체 보기":
    st.header("📖 전체 단어 목록")
    df = get_all_questions_df()
    if not df.empty:
        st.dataframe(df, use_container_width=True)
    else:
        st.warning("데이터가 없습니다.")

# (C) 현황판
elif mode == "📊 현황판":
    st.header("📊 학습 현황판")
    df = get_merged_data()
    
    if df.empty: st.warning("데이터가 없습니다.")
    else:
        # 상태 분류
        def classify(row):
            if pd.isna(row.get('last_result')) or row.get('last_result') == '': return "⚪ 미진행"
            if row.get('last_result') == 1: return "🟢 암기"
            return "🔴 틀린 문제"

        df['상태'] = df.apply(classify, axis=1)
        
        opt = st.radio("필터", ["전체", "🟢 암기", "🔴 틀린 문제", "⚪ 미진행"], horizontal=True)
        
        files = df['source_file'].unique() if 'source_file' in df.columns else []
        for f in files:
            grp = df[df['source_file'] == f]
            total = len(grp)
            memo = len(grp[grp['상태']=="🟢 암기"])
            rate = (memo/total)*100 if total>0 else 0
            
            if "암기" in opt: view = grp[grp['상태']=="🟢 암기"]
            elif "틀린" in opt: view = grp[grp['상태']=="🔴 틀린 문제"]
            elif "미진행" in opt: view = grp[grp['상태']=="⚪ 미진행"]
            else: view = grp
            
            filtered_cnt = len(view)
            
            with st.expander(f"📂 {f} | 암기율 {rate:.1f}% ({memo}/{total})"):
                st.caption(f"표시된 단어: {filtered_cnt}개")
                if not view.empty:
                    st.dataframe(view[['question', 'explanation', 'additional_info', '상태']], use_container_width=True)
                else:
                    st.info("해당하는 단어가 없습니다.")

# (D) 테스트
else:
    if not st.session_state['is_running']:
        q_data = pd.DataFrame()
        if 'target_df' not in st.session_state:
             # 홈에서 선택 안 했으면 전체 로드
             st.session_state['target_df'] = get_merged_data()
        
        base_df = st.session_state['target_df']
        if base_df.empty:
            st.warning("학습할 데이터가 없습니다. 홈에서 단어장을 선택해주세요.")
        else:
            if mode == "🎲 랜덤 테스트":
                st.subheader("🎲 랜덤 테스트")
                filter_opt = st.radio("기준", ["전체", "✅ 맞은 문제만", "🔴 틀린 문제만", "🆕 안 푼 문제만"], horizontal=True)
                
                target = base_df
                if "맞은" in filter_opt: target = base_df[base_df['last_result'] == 1]
                elif "틀린" in filter_opt: target = base_df[base_df['last_result'] == 0]
                elif "안 푼" in filter_opt: target = base_df[(base_df['last_result'].isna()) | (base_df['last_result'] == '')]
                
                cnt = len(target)
                if cnt == 0: st.warning("조건에 맞는 문제가 없습니다.")
                else:
                    num = st.number_input("문제 수", 1, cnt, min(10, cnt))
                    if st.button("시작"):
                        q_data = target.sample(n=num)

            elif mode == "🧠 오답/스마트 복습":
                st.subheader("🧠 스마트 복습")
                now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                target = base_df[base_df['next_review'] <= now_str]
                st.write(f"복습 대상: {len(target)}개")
                if st.button("복습 시작"):
                    q_data = target
            
            if not q_data.empty:
                st.session_state['quiz_list'] = q_data.to_dict('records')
                st.session_state['idx'] = 0
                st.session_state['user_answers'] = {}
                st.session_state['is_running'] = True
                st.rerun()
    
    else:
        # 문제 풀이 화면
        q_list = st.session_state['quiz_list']
        idx = st.session_state['idx']
        
        # JS 키보드 (동일)
        components.html("""<script>
        if (!window.cbtKeyListener) {
            window.cbtKeyListener = function(e) {
                const parentDoc = window.parent.document;
                const main = parentDoc.querySelector('section[data-testid="stMain"]');
                if(!main) return;
                const k = e.keyCode;
                if(k==49||k==97) { main.querySelectorAll('div[role="radiogroup"] label')[0]?.click(); }
                if(k==50||k==98) { main.querySelectorAll('div[role="radiogroup"] label')[1]?.click(); }
                if(k==51||k==99) { main.querySelectorAll('div[role="radiogroup"] label')[2]?.click(); }
                if(k==52||k==100) { main.querySelectorAll('div[role="radiogroup"] label')[3]?.click(); }
                if(k==13) { Array.from(main.querySelectorAll('button')).find(b=>b.innerText.includes("정답"))?.click(); }
                if(k==39||k==107) { Array.from(main.querySelectorAll('button')).find(b=>b.innerText.includes("다음")||b.innerText.includes("제출"))?.click(); }
            };
            window.parent.document.addEventListener('keydown', window.cbtKeyListener);
        }
        </script>""", height=0)

        if idx < len(q_list):
            q = q_list[idx]
            st.progress(idx / len(q_list))
            st.caption(f"Q{idx+1}/{len(q_list)} | 📂 {q.get('source_file','')}")
            st.markdown(f"### {q['question']}")
            
            add_info = q.get('additional_info', '')
            with st.expander("📝 힌트/추가정보", expanded=False):
                if add_info: st.info(add_info)
                else: st.caption("없음")
            
            opts = [q['option1'], q['option2'], q['option3'], q['option4']]
            user_ans = st.radio("정답", opts, key=f"q_{idx}")
            
            c1, c2, c3 = st.columns([1,2,1])
            with c2:
                if st.button("👀 정답 확인 (Enter)", use_container_width=True):
                    ans_idx = int(q['answer']) - 1
                    real = opts[ans_idx]
                    if user_ans == real: st.success("정답! ⭕")
                    else: st.error(f"땡! 정답: {real}")
                    st.info(q['explanation'])
            with c3:
                btn_txt = "다음 ➡️" if idx < len(q_list)-1 else "제출 🏁"
                if st.button(btn_txt, type="primary", use_container_width=True):
                    st.session_state['user_answers'][idx] = user_ans
                    st.session_state['idx'] += 1
                    st.rerun()
            
            st.divider()
            if st.button("🚫 그만두기 (메인으로)"): st.session_state['is_running'] = False; st.rerun()
            
        else:
            # 결과 화면
            st.balloons()
            score = 0
            results = []
            for i, q in enumerate(q_list):
                u = st.session_state['user_answers'].get(i)
                opts = [q['option1'], q['option2'], q['option3'], q['option4']]
                real = opts[int(q['answer'])-1]
                correct = (u == real)
                if correct: score+=1
                results.append({'q':q, 'user':u, 'correct':correct, 'real':real})
            
            st.metric("점수", f"{score}/{len(q_list)}")
            
            if st.button("💾 기록 저장하고 메인으로 (Top)", type="primary"):
                for r in results:
                    save_history_sheet(r['q'], opts.index(r['user'])+1 if r['user'] in opts else 0, r['correct'])
                st.session_state['is_running'] = False
                st.rerun()
                
            # 결과 리스트 보여주기 (생략 - 위와 동일 로직)
            for r in results:
                icon = "⭕" if r['correct'] else "❌"
                with st.expander(f"{icon} {r['q']['question']}"):
                    st.write(f"내 답: {r['user']} | 정답: {r['real']}")
                    st.caption(r['q']['explanation'])

            st.divider()
            c1, c2 = st.columns(2)
            with c1:
                if st.button("💾 저장하고 나가기"):
                    for r in results:
                        save_history_sheet(r['q'], opts.index(r['user'])+1 if r['user'] in opts else 0, r['correct'])
                    st.session_state['is_running'] = False
                    st.rerun()
            with c2:
                if st.button("🗑️ 저장 안 하고 나가기"):
                    st.session_state['is_running'] = False

                    st.rerun()
