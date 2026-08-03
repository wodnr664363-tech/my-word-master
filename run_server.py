import os
import subprocess
import webbrowser
import time
import threading

def open_browser():
    # 1.5초 대기 후 브라우저 실행 (서버가 켜질 시간을 벌어줌)
    time.sleep(1.5)
    print("브라우저를 엽니다: http://127.0.0.1:8000/")
    webbrowser.open("http://127.0.0.1:8000/")

if __name__ == "__main__":
    # 브라우저 여는 스레드 백그라운드 시작
    threading.Thread(target=open_browser, daemon=True).start()
    
    # 장고 서버 실행
    print("장고 서버를 시작합니다...")
    try:
        subprocess.run(["python", "manage.py", "runserver"])
    except KeyboardInterrupt:
        print("서버를 종료합니다.")
