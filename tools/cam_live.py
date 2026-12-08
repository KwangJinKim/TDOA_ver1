"""Live USB camera window for board inspection; saves the latest frame every 2 s (cam_latest.jpg).

Reopens the camera automatically when frames go all-black (seen when the camera resets on a
shared USB hub). Close the window or press q to quit.

usage: python tools/cam_live.py
"""
import cv2, time
OUT = "cam_latest.jpg"
W = "CCD camera (q to close)"
def opencam():
    while True:
        cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1920); cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
        if cap.isOpened() and cap.get(3) > 0:
            print(time.strftime("%H:%M:%S"), "open", cap.get(3), cap.get(4), flush=True); return cap
        cap.release(); time.sleep(1)
cap = opencam()
cv2.namedWindow(W, cv2.WINDOW_NORMAL); cv2.resizeWindow(W, 1200, 900)
cv2.setWindowProperty(W, cv2.WND_PROP_TOPMOST, 1)
last = 0; bad_since = None; reopens = 0
while True:
    ok, f = cap.read()
    if ok and f.max() > 0:
        bad_since = None
        cv2.imshow(W, f)
        if time.time() - last > 2: cv2.imwrite(OUT, f); last = time.time(); print(time.strftime("%H:%M:%S"), "mean", round(f.mean(), 1), flush=True)
    else:
        bad_since = bad_since or time.time()
        if time.time() - bad_since > 1.0:
            reopens += 1; print(time.strftime("%H:%M:%S"), f"black/no frame -> reopen #{reopens}", flush=True)
            cap.release(); time.sleep(0.5); cap = opencam(); bad_since = None
    if (cv2.waitKey(1) & 0xFF) == ord('q') or cv2.getWindowProperty(W, cv2.WND_PROP_VISIBLE) < 1: break
cap.release(); cv2.destroyAllWindows()
