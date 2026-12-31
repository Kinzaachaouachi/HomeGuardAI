"""HomeGuard S4 : demonstration locale, porte virtuelle uniquement."""
import argparse
from pathlib import Path
from collections import deque
from datetime import datetime
import time
import urllib.request
import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent
MODELS = ROOT / 'models'
DATA = ROOT / 'data' / 'residents'
FILES = {
    'face_detection_yunet_2023mar.onnx': 'face_detection_yunet',
    'face_recognition_sface_2021dec.onnx': 'face_recognition_sface',
}
THRESHOLD = 0.50  # experimental cosine threshold, NOT measured accuracy


def download_models():
    MODELS.mkdir(exist_ok=True)
    for name, folder in FILES.items():
        path = MODELS / name
        if path.exists() and path.stat().st_size > 10000:
            continue
        url = f'https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/{folder}/{name}'
        print('Telechargement :', name, flush=True)
        tmp = path.with_suffix('.part')
        with urllib.request.urlopen(url, timeout=120) as response, tmp.open('wb') as out:
            while chunk := response.read(256 * 1024):
                out.write(chunk)
        if tmp.stat().st_size < 10000:
            raise RuntimeError('Fichier modele incomplet')
        tmp.replace(path)
    print('Modeles disponibles.')


def match(feature, gallery):
    if not gallery:
        return None, 0.0
    scores = sorted(((float(np.max(samples @ feature)), name) for name, samples in gallery.items()), reverse=True)
    score, name = scores[0]
    if score < THRESHOLD or (len(scores) > 1 and score - scores[1][0] < .08):
        return None, score
    return name, score


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--download', action='store_true')
    parser.add_argument('--name', default='Resident 1')
    parser.add_argument('--camera', type=int, default=0)
    args = parser.parse_args()
    if args.download:
        download_models()
        return
    if any(not (MODELS / name).exists() for name in FILES):
        print('Executer d abord : python main_v3.py --download')
        return
    detector = cv2.FaceDetectorYN.create(str(MODELS / next(iter(FILES))), '', (640, 480), .9, .3, 5000)
    recognizer = cv2.FaceRecognizerSF.create(str(MODELS / list(FILES)[1]), '')
    DATA.mkdir(parents=True, exist_ok=True)
    gallery = {}
    for path in DATA.glob('*.npy'):
        try:
            a = np.load(path, allow_pickle=False).astype(np.float32)
            if a.ndim == 2 and a.shape[1] == 128 and len(a) and np.isfinite(a).all():
                gallery[path.stem] = a / np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-8)
        except Exception:
            print('Fichier ignore:', path.name)
    name = ''.join(c for c in args.name if c.isalnum() or c in ' _-').strip()[:40] or 'Resident 1'
    cap = cv2.VideoCapture(args.camera, cv2.CAP_DSHOW) if __import__('os').name == 'nt' else cv2.VideoCapture(args.camera)
    if not cap.isOpened():
        cap.release(); cap = cv2.VideoCapture(args.camera)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640); cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    import pygame as pg
    pg.init()
    W,H = 1200,760
    screen = pg.display.set_mode((W,H),pg.RESIZABLE)
    pg.display.set_caption('HomeGuard AI V3 | Live camera - maquette')
    canvas = pg.Surface((W,H)); clock=pg.time.Clock()
    fonts={n:pg.font.SysFont('segoeui',n,bold=n>=24) for n in (12,14,16,18,24,30)}
    BG='#101923'; PANEL='#192733'; TEXT='#e7edf3'; MUTED='#9aafbf'; GREEN='#55d6a0'; RED='#ff7582'; BLUE='#76b9f5'; ORANGE='#ffbe70'
    def rect(c,r,rad=0,width=0): pg.draw.rect(canvas,c,r,width,border_radius=rad)
    def text(s,x,y,n=16,c=TEXT): canvas.blit(fonts[n].render(str(s),True,c),(x,y))
    def line(c,a,b,w=1): pg.draw.line(canvas,c,a,b,w)
    def room(x,y,w,h,label,c):
        rect(c,(x,y,w,h)); rect('#b6b9b2',(x,y,w,h),0,4); text(label,x+12,y+10,14)
    def person(x,y,label,c):
        x,y=int(x),int(y)
        pg.draw.ellipse(canvas,'#15232b',(x-15,y+12,30,12)); pg.draw.circle(canvas,c,(x,y-8),9)
        rect(c,(x-12,y+2,24,22),8); text(label[:24],x-35,y-40,12,c)
    inside = set()
    history=deque(maxlen=5)
    def log(msg): history.appendleft((datetime.now().strftime('%H:%M:%S'),msg))
    log('Demarrage - vision locale')
    votes=deque(maxlen=3); samples=[]; enroll=False; last_sample=0.; last_frame=0.; last_seen=0.; door=0.; y=530.; phase='idle'; resident=None; armed=True; absent_since=None; closed_at=0.; status='En attente'; score=0.; frame_view=None; result='none'; last_status=''; running=True; buttons=[]
    def reset():
        nonlocal phase, door, y, resident, armed, absent_since, enroll, samples, result
        inside.clear(); phase='idle'; door=0.; y=530.; resident=None; armed=False; absent_since=None; enroll=False; samples=[]; result='none'; votes.clear()
    try:
        while running:
            dt=min(clock.tick(60)/1000,.1); now=time.monotonic()
            for e in pg.event.get():
                if e.type==pg.QUIT: running=False
                action=None
                if e.type==pg.KEYDOWN:
                    if e.key==pg.K_ESCAPE: running=False
                    if e.key==pg.K_e: action='enroll'
                    if e.key==pg.K_r: action='reset'
                if e.type==pg.MOUSEBUTTONDOWN and e.button==1:
                    sw,sh=screen.get_size(); p=(e.pos[0]*W/sw,e.pos[1]*H/sh)
                    action=next((key for r,key in buttons if r.collidepoint(p)),None)
                if action=='reset': reset(); log('Reinitialisation')
                if action=='enroll':
                    reset(); enroll=True; last_sample=0.; log('Inscription volontaire : '+name)
            if now-last_frame>=.20:
                last_frame=now
                ok, frame=cap.read() if cap.isOpened() else (False,None)
                if not ok:
                    result='offline'; frame_view=None; votes.clear(); armed=False; absent_since=None
                else:
                    frame=cv2.resize(frame,(640,480)); detector.setInputSize((640,480)); _,faces=detector.detect(frame)
                    n=0 if faces is None else len(faces); result='none' if n==0 else 'multiple' if n>1 else 'unknown'; score=0.; candidate=None
                    if n==1:
                        f=faces[0]; x0,y0,w,h=map(int,f[:4]);
                        if w>=80 and h>=80:
                            aligned=recognizer.alignCrop(frame,f); feat=recognizer.feature(aligned).reshape(-1).astype(np.float32); feat/=max(float(np.linalg.norm(feat)),1e-8)
                            if enroll and now-last_sample>=.45:
                                samples.append(feat.copy()); last_sample=now
                                if len(samples)>=15:
                                    arr=np.asarray(samples,dtype=np.float32); np.save(DATA / (name+'.npy'),arr); gallery[name]=arr; enroll=False; samples=[]; votes.clear(); armed=False; log('Resident inscrit : '+name)
                            if not enroll:
                                candidate,score=match(feat,gallery)
                        color=(80,220,110) if candidate else (70,70,245)
                        cv2.rectangle(frame,(x0,y0),(x0+w,y0+h),color,2)
                        cv2.putText(frame,candidate or ('Inscription' if enroll else 'Inconnu'),(max(0,x0),max(20,y0-10)),cv2.FONT_HERSHEY_SIMPLEX,.7,color,2)
                        if candidate: result='known'
                    elif n>1:
                        for f in faces:
                            x0,y0,w,h=map(int,f[:4]); cv2.rectangle(frame,(x0,y0),(x0+w,y0+h),(70,70,245),2)
                    frame_view=frame
                    if result=='none':
                        if absent_since is None: absent_since=now
                        if now-absent_since>=1.2 and phase=='idle' and not enroll: armed=True
                    else: absent_since=None
                    if enroll or result!='known': votes.clear()
                    else: votes.append(candidate)
                    if armed and not enroll and phase=='idle' and len(votes)==3 and votes.count(candidate)>=2 and candidate is not None:
                        resident=candidate; phase='opening'; armed=False; y=530.; log('Acces virtuel : '+resident)
            if result=='offline' or result=='multiple' or (result=='unknown' and phase in ('opening','entering')):
                if phase in ('opening','entering'): phase='closing'; log('Acces interrompu')
            if phase=='opening':
                door=min(1.,door+dt*2)
                if door>=1.: phase='entering'
            elif phase=='entering':
                y=max(355.,y-dt*95)
                if y<=355.:
                    inside.add(resident); phase='closing'; log('Resident entre dans la maison')
            elif phase=='closing':
                door=max(0.,door-dt*2)
                if door<=0.: phase='idle'; resident=None; votes.clear(); absent_since=None
            if enroll: status=f'Inscription {len(samples)}/15 - tourner doucement'; col=BLUE
            elif result=='offline': status='Camera indisponible'; col=RED
            elif result=='multiple': status='Plusieurs visages - acces bloque'; col=RED
            elif result=='unknown': status='Visiteur inconnu - acces bloque'; col=RED
            elif phase!='idle': status='Acces virtuel : '+(resident or ''); col=GREEN
            elif result=='known': status='Resident reconnu' if armed else 'Resident reconnu - reculer pour rearmer'; col=GREEN
            else: status='Surveillance active'; col=MUTED
            if status!=last_status and not enroll: log(status); last_status=status
            canvas.fill(BG); text('HOMEGUARD',24,16,30); text('AI / LIVE CAMERA',238,28,16,BLUE); text('V3 | MAQUETTE VIRTUELLE',915,26,14,MUTED)
            rect(PANEL,(20,66,760,650),14); rect(PANEL,(796,66,384,650),14)
            text('PLAN DE SURVEILLANCE',38,80,18); rect('#253e38',(36,112,728,586),10)
            rect('#414b52',(36,646,728,52)); line('#a8a99a',(40,672),(760,672),2)
            rect('#777d74',(365,420,110,226)); rect('#53665e',(72,130,660,300),5)
            room(80,138,240,155,'SALON','#52646e'); room(320,138,220,155,'CHAMBRE','#565d71'); room(540,138,184,284,'GARAGE','#4b5961'); room(80,293,240,129,'CUISINE','#666d61'); room(320,293,220,129,'ENTREE','#657077')
            rect('#82949b',(105,181,120,45),8); rect('#82949b',(105,222,45,42),8); rect('#354b55',(242,188,45,58),5)
            rect('#b0a9a0',(347,170,92,72),5); rect('#d1cbc1',(350,172,86,22),4); rect('#9ba7b1',(570,190,108,176),18); rect('#3e5462',(582,221,84,85),8)
            rect('#354b55',(105,331,180,25),5); rect('#b4a78e',(165,370,65,34),8)
            for x,z in [(64,470),(64,570),(735,474),(735,574),(260,555),(580,555)]: pg.draw.circle(canvas,'#37634e',(x,z),20); pg.draw.circle(canvas,'#508367',(x-5,z-5),11)
            rect(col,(324,482,192,144),7,2); text('ZONE DE CONTROLE',340,608,12,ORANGE)
            rect('#19242b',(388,414,64,14)); line('#c4a47c',(388,421),(388+64*(1-door),421-55*door),7)
            rect('#c3d2da',(409,427,22,13),3); pg.draw.circle(canvas,'#273b4b',(420,433),4)
            pg.draw.circle(canvas,GREEN if col==GREEN else '#284538',(470,403),10); pg.draw.circle(canvas,RED if col==RED else '#492e36',(497,403),10)
            for i, occupant in enumerate(sorted(inside - ({resident} if phase!='idle' else set()))[:4]):
                person(125+i*78,252,occupant,GREEN)
            if phase!='idle': person(420,y,resident or 'Resident',GREEN)
            elif result in ('known','unknown','multiple'): person(420,530,'Resident' if result=='known' else 'Inconnu',col)
            text('CAMERA REELLE / EDGE LOCAL',812,80,18)
            rect('#0b141d',(812,112,352,264),8)
            if frame_view is not None:
                rgb=cv2.cvtColor(cv2.resize(frame_view,(352,264)),cv2.COLOR_BGR2RGB); surface=pg.surfarray.make_surface(np.swapaxes(rgb,0,1)); canvas.blit(surface,(812,112))
            else: text('Camera indisponible',842,225,18,RED)
            text(status[:46],812,389,14,col); text('Porte : '+('ouverte' if door>.95 else 'fermee' if door<.05 else 'en mouvement'),812,416,16)
            text(f'Residents inscrits : {len(gallery)} | Score cosinus : {score:.2f}',812,444,14,MUTED)
            buttons.clear()
            for label,key,x,w in [('Inscrire (E)','enroll',812,170),('Reset (R)','reset',990,174)]:
                r=pg.Rect(x,470,w,38); rect('#30495b',r,7); text(label,x+12,480,14); buttons.append((r,key))
            text('JOURNAL LOCAL',812,525,14,BLUE)
            for i,(stamp,msg) in enumerate(history): text(stamp,812,552+i*25,12,MUTED); text(msg[:40],877,552+i*25,12)
            text('E : inscription consentie | R : reset | Echap : quitter',26,731,14,MUTED); text('Porte virtuelle uniquement',945,731,14,ORANGE)
            screen.blit(pg.transform.smoothscale(canvas,screen.get_size()),(0,0)); pg.display.flip()
    finally:
        cap.release(); pg.quit()


if __name__=='__main__': main()
