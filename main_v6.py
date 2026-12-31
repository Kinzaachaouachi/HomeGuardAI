"""HomeGuard V6 — maquette Pygame, webcam locale, aucune serrure réelle."""
import argparse
from dataclasses import dataclass
from math import hypot
from pathlib import Path
from collections import deque
from datetime import datetime
import time
import urllib.request

ROOT = Path(__file__).resolve().parent
MODELS = ROOT / 'models'
DATA = ROOT / 'data' / 'residents' / 'faces'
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
    import numpy as np
    if not gallery:
        return None, 0.0
    scores = sorted(((float(np.max(samples @ feature)), name) for name, samples in gallery.items()), reverse=True)
    score, name = scores[0]
    if score < THRESHOLD or (len(scores) > 1 and score - scores[1][0] < .08):
        return None, score
    return name, score


def group_decision(names):
    if not names or len(names) > 2:
        return 'blocked'
    known = [n for n in names if n]
    if len(set(known)) != len(known):
        return 'blocked'
    if len(known) == len(names):
        return 'allowed'
    if known and len(names) == 2:
        return 'guest'
    return 'blocked'



@dataclass
class Face:
    box: tuple
    feature: object
    name: str | None = None
    score: float = 0.
    id: int = 0

class Tracker:
    """IDs temporaires. Association 1-à-1 par apparence et proximité."""
    def __init__(self):
        self.previous = []
        self.next_id = 1

    def update(self, faces):
        # Une disparition invalide l'autorisation plutôt que de réutiliser un ID.
        pairs = []
        for i, old in enumerate(self.previous):
            for j, new in enumerate(faces):
                if old.feature is None or new.feature is None:
                    continue
                if old.name != new.name:
                    continue
                sim = float(old.feature @ new.feature)
                ax, ay, aw, ah = old.box
                bx, by, bw, bh = new.box
                distance = hypot(ax+aw/2-bx-bw/2, ay+ah/2-by-bh/2)
                if sim >= .58 and distance < 180:
                    pairs.append((sim-distance/1000, i, j))
        used_old, used_new = set(), set()
        for _, i, j in sorted(pairs, reverse=True):
            if i not in used_old and j not in used_new:
                faces[j].id = self.previous[i].id
                used_old.add(i); used_new.add(j)
        for face in faces:
            if not face.id:
                face.id = self.next_id
                self.next_id += 1
        self.previous = faces
        return faces

@dataclass
class Visitor:
    id: int
    name: str | None
    y: float = 475.
    entered: bool = False

class Access:
    """Machine à états indépendante de Pygame et de la webcam."""
    def __init__(self):
        self.inside = []
        self.reset()

    def reset(self):
        self.phase = 'idle'
        self.door = 0.
        self.people = []
        self.votes = deque(maxlen=3)
        self.signature = ()
        self.latest = ()
        self.verified_at = float('-inf')
        self.deadline = 0.
        self.reason = ''
        self.approach_y = 670.
        self.inside.clear()

    def arrive(self, now):
        if self.phase != 'idle': return False
        self.phase = 'approach'
        self.approach_y = 670.
        self.people = []
        self.votes.clear()
        self.signature = self.latest = ()
        self.reason = ''
        return True

    def start_scan(self, now):
        self.phase = 'scan'
        self.deadline = now+15

    def deny(self, reason, now):
        self.reason = reason
        self.phase = 'denied'
        self.deadline = now+3

    def observe(self, faces, now, valid=True):
        sig = tuple(sorted((f.id, f.name or '') for f in faces))
        self.latest = sig if valid else ()
        self.verified_at = now
        if self.phase in ('guest','opening','entering','closing'):
            # Toute modification du groupe (y compris une disparition) invalide
            # la session. Les avatars déjà entrés ne ressortent pas artificiellement.
            if not valid or sig != self.signature:
                self.deny('Groupe modifie / arrivee tardive',now)
            return
        if self.phase != 'scan': return
        if not valid or not sig:
            self.votes.clear()
            return
        self.votes.append(sig)
        if len(self.votes)<3 or any(v!=sig for v in self.votes): return
        self.signature = sig
        self.people = [Visitor(f.id,f.name) for f in sorted(faces,key=lambda f:f.box[0])]
        decision = group_decision([f.name for f in faces])
        if decision=='allowed':
            self.phase='opening'
        elif decision=='guest':
            self.phase='guest'
            self.deadline=now+15
        else:
            self.deny('Aucun acces autorise',now)

    def confirm(self, now):
        if (self.phase=='guest' and now<self.deadline and
            now-self.verified_at<=1.2 and self.latest==self.signature):
            self.phase='opening'
            return True
        return False

    def update(self, dt, now):
        if self.phase in ('scan','guest') and now>=self.deadline:
            self.deny('Delai expire',now)
        if self.phase in ('guest','opening','entering','closing') and now-self.verified_at>1.2:
            self.deny('Camera / verification perdue',now)
        if self.phase=='approach':
            self.approach_y=max(475.,self.approach_y-100*dt)
            if self.approach_y<=475.: self.start_scan(now)
        elif self.phase=='opening':
            self.door=min(1.,self.door+dt*2)
            if self.door>=1.: self.phase='entering'
        elif self.phase=='entering':
            # Une seule personne franchit le seuil à la fois.
            current=next((p for p in self.people if not p.entered),None)
            if current:
                current.y=max(355.,current.y-110*dt)
                if current.y<=355.:
                    current.entered=True
                    if current.name is None or current.name not in self.inside:
                        self.inside.append(current.name or 'Invite')
            if all(p.entered for p in self.people): self.phase='closing'
        elif self.phase=='closing':
            self.door=max(0.,self.door-dt*2)
            if self.door==0.: self.phase='idle'; self.people=[]
        elif self.phase=='denied':
            self.door=max(0.,self.door-dt*3)
            if now>=self.deadline and self.door==0.: self.phase='retreat'
        elif self.phase=='retreat':
            self.approach_y=min(670.,self.approach_y+100*dt)
            for p in self.people:
                if not p.entered: p.y=min(670.,p.y+100*dt)
            if (all(p.entered or p.y>=670. for p in self.people) if self.people else self.approach_y>=670.):
                self.phase='idle'; self.people=[]

    @property
    def camera_needed(self):
        return self.phase in ('scan','guest','opening','entering','closing')

def self_test():
    import unittest
    import numpy as np
    def faces(*names):
        return [Face((100+i*130,100,100,100),None,n,id=i+1) for i,n in enumerate(names)]
    def scan(*names):
        a=Access(); a.start_scan(0)
        for t in (.2,.4,.6): a.observe(faces(*names),t)
        return a
    class Tests(unittest.TestCase):
        def test_single(self): self.assertEqual(scan('A').phase,'opening')
        def test_two(self): self.assertEqual(scan('A','B').phase,'opening')
        def test_unknown(self): self.assertEqual(scan(None,None).phase,'denied')
        def test_duplicate(self): self.assertEqual(scan('A','A').phase,'denied')
        def test_guest(self):
            a=scan('A',None); self.assertEqual(a.phase,'guest'); self.assertEqual(a.door,0)
            self.assertTrue(a.confirm(.7)); self.assertEqual(a.phase,'opening')
        def test_timeout(self):
            a=scan('A',None); a.update(.1,16); self.assertEqual(a.phase,'denied')
        def test_refusal(self):
            a=scan('A',None); a.deny('refus',.7); self.assertFalse(a.confirm(.8))
        def test_changed_guest(self):
            a=scan('A',None); f=faces('A',None); f[1].id=3; a.observe(f,.8)
            self.assertEqual(a.phase,'denied')
        def test_late(self):
            a=scan('A'); a.update(.4,.9); a.observe(faces('A',None),1.)
            self.assertEqual(a.phase,'denied'); a.update(.4,1.4); self.assertEqual(a.door,0.)
        def test_individual_entry(self):
            a=scan('A','B'); t=.6
            for i in range(60):
                t+=.1; a.observe(faces('A','B'),t); a.update(.1,t)
                if len(a.inside)==1: self.assertFalse(a.people[1].entered)
                if a.phase=='idle': break
            self.assertEqual(a.inside,['A','B']); self.assertEqual(a.door,0)
        def test_tracker(self):
            tr=Tracker(); x=np.eye(128)
            first=tr.update([Face((0,0,100,100),x[0],'A'),Face((120,0,100,100),x[1],None)])
            second=tr.update([Face((110,0,100,100),x[1],None),Face((10,0,100,100),x[0],'A')])
            self.assertEqual([f.id for f in second],[first[1].id,first[0].id])
            third=tr.update([Face((110,0,100,100),x[2],None)])
            self.assertNotEqual(third[0].id,second[0].id)
        def test_missing_camera(self):
            a=scan('A'); a.update(.1,2.); self.assertEqual(a.phase,'denied')
        def test_standby(self):
            a=Access(); self.assertFalse(a.camera_needed); a.arrive(0)
            for i in range(21): a.update(.1,i*.1)
            self.assertTrue(a.camera_needed)
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(Tests)
    return unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--download',action='store_true')
    parser.add_argument('--camera',type=int,default=0)
    parser.add_argument('--name',default='')
    parser.add_argument('--demo',action='store_true',help='Scenarios fictifs sans webcam ni modeles')
    parser.add_argument('--self-test',action='store_true')
    args=parser.parse_args()
    if args.self_test: raise SystemExit(0 if self_test() else 1)
    if args.download: download_models(); return
    import numpy as np
    import pygame as pg
    if not args.demo:
        import cv2
        if any(not (MODELS/n).exists() for n in FILES):
            print('Executer : python main_v6.py --download'); return
        detector=cv2.FaceDetectorYN.create(str(MODELS/next(iter(FILES))),'',(640,480),.9,.3,5000)
        recognizer=cv2.FaceRecognizerSF.create(str(MODELS/list(FILES)[1]),'')
    gallery={}
    DATA.mkdir(parents=True,exist_ok=True)
    for path in DATA.glob('*.npy'):
        try:
            a=np.load(path,allow_pickle=False).astype(np.float32)
            if a.ndim==2 and a.shape[1]==128 and len(a) and np.isfinite(a).all():
                gallery[path.stem]=a/np.maximum(np.linalg.norm(a,axis=1,keepdims=True),1e-8)
        except (ValueError,OSError): print('Profil ignore:',path.name)
    pg.init()
    W,H=1200,760
    screen=pg.display.set_mode((W,H),pg.RESIZABLE)
    pg.display.set_caption('HomeGuard AI V6 | Simulation')
    canvas=pg.Surface((W,H)); clock=pg.time.Clock()
    fonts={n:pg.font.SysFont('segoeui',n,bold=n>=20) for n in (12,14,16,18,20,24,30)}
    BG='#101923'; PANEL='#192733'; TEXT='#e7edf3'; MUTED='#9aafbf'; GREEN='#55d6a0'; RED='#ff7582'; BLUE='#76b9f5'; ORANGE='#ffbe70'
    def rect(c,r,rad=0,width=0): pg.draw.rect(canvas,c,r,width,border_radius=rad)
    def text(s,x,y,n=16,c=TEXT,maxwidth=None):
        s=str(s); f=fonts[n]
        if maxwidth:
            while len(s)>1 and f.size(s)[0]>maxwidth: s=s[:-2]+'…'
        canvas.blit(f.render(s,True,c),(x,y))
    def line(c,a,b,w=1): pg.draw.line(canvas,c,a,b,w)
    def room(x,y,w,h,label,c):
        rect(c,(x,y,w,h)); rect('#b6b9b2',(x,y,w,h),0,4); text(label,x+12,y+10,14)
    def person(x,y,label,c):
        x,y=int(x),int(y)
        pg.draw.ellipse(canvas,'#15232b',(x-15,y+12,30,12))
        pg.draw.circle(canvas,c,(x,y-8),9); rect(c,(x-12,y+2,24,22),8)
        text(label,x-28,y-39,12,c,100)
    buttons=[]
    def button(label,key,x,y,w,h=34,enabled=True,color='#30495b'):
        r=pg.Rect(x,y,w,h); rect(color if enabled else '#26333d',r,7)
        text(label,x+10,y+8,14,TEXT if enabled else MUTED,w-18)
        if enabled: buttons.append((r,key))
    a=Access(); tracker=Tracker(); history=deque(maxlen=5)
    def log(s): history.appendleft((datetime.now().strftime('%H:%M:%S'),s))
    log('Simulation prete')
    cap=None; frame_view=None; faces=[]; last_read=0.; last_phase=''; running=True
    editing=False; enrolling=False; name_input=args.name[:40]; samples=[]; last_sample=0.; enroll_deadline=0.
    demo_choice=1; demo_late=False; enrollment_notice=''
    def close_camera():
        nonlocal cap,frame_view,faces
        if cap is not None: cap.release()
        cap=None; frame_view=None; faces=[]
    def open_camera():
        nonlocal cap
        if args.demo: return True
        cap=cv2.VideoCapture(args.camera,cv2.CAP_DSHOW) if __import__('os').name=='nt' else cv2.VideoCapture(args.camera)
        if not cap.isOpened(): cap.release(); cap=cv2.VideoCapture(args.camera)
        if cap.isOpened():
            cap.set(cv2.CAP_PROP_FRAME_WIDTH,640); cap.set(cv2.CAP_PROP_FRAME_HEIGHT,480)
            return True
        close_camera(); return False
    try:
        while running:
            dt=min(clock.tick(60)/1000,.1); now=time.monotonic()
            action=None
            for e in pg.event.get():
                if e.type==pg.QUIT: running=False
                if e.type==pg.KEYDOWN:
                    if editing:
                        if e.key==pg.K_ESCAPE: editing=False
                        elif e.key==pg.K_BACKSPACE: name_input=name_input[:-1]
                        elif e.key==pg.K_RETURN: action='capture'
                        elif e.unicode and len(name_input)<40: name_input+=e.unicode
                        continue
                    keymap={pg.K_a:'arrival',pg.K_e:'enroll',pg.K_r:'reset',pg.K_y:'allow',pg.K_n:'deny',pg.K_l:'late',pg.K_1:'demo1',pg.K_2:'demo2',pg.K_3:'demo3',pg.K_4:'demo4'}
                    if e.key==pg.K_ESCAPE: running=False
                    action=keymap.get(e.key,action)
                if e.type==pg.MOUSEBUTTONDOWN and e.button==1:
                    sw,sh=screen.get_size()
                    point=(e.pos[0]*W/sw,e.pos[1]*H/sh)
                    action=next((key for r,key in buttons if r.collidepoint(point)),action)
            if not running: break
            if action=='reset':
                close_camera(); a.reset(); tracker=Tracker(); enrolling=editing=False; samples=[]; demo_late=False; log('Simulation reinitialisee')
            if action and action.startswith('demo') and args.demo and a.phase=='idle':
                demo_choice=int(action[-1])
            if action=='arrival' and a.phase=='idle' and not editing and not enrolling:
                tracker=Tracker(); demo_late=False; a.arrive(now); log('Personne en approche')
            if action=='late' and args.demo and a.phase in ('guest','opening','entering','closing'):
                demo_late=True
            if action=='enroll' and not args.demo and a.phase=='idle' and not enrolling:
                editing=True; name_input=args.name[:40]; enrollment_notice=''
            if action=='capture' and editing:
                clean=''.join(c for c in name_input if c.isalnum() or c in ' _-').strip()[:40]
                if not clean or clean.casefold() in {n.casefold() for n in gallery} or clean.upper() in {'CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))}:
                    enrollment_notice='Nom invalide ou deja inscrit'
                else:
                    editing=False; name_input=clean; samples=[]; last_sample=0.
                    enrolling=open_camera(); enroll_deadline=time.monotonic()+60
                    log('Inscription : '+clean if enrolling else 'Camera indisponible')
            # Ouvrir uniquement quand le personnage atteint le seuil.
            previous_phase=a.phase
            a.update(dt,now)
            if previous_phase=='approach' and a.phase=='scan':
                if not open_camera(): a.deny('Camera indisponible',time.monotonic())
                else: a.deadline=time.monotonic()+15; log('Camera activee par presence')
                last_read=0.
            if (a.camera_needed or enrolling) and now-last_read>=.18:
                last_read=now
                valid=True; found=[]
                if args.demo:
                    labels={1:['Cyrine'],2:['Cyrine','Molka'],3:['Cyrine',None],4:[None,None]}[demo_choice]
                    if demo_late: labels=labels+[None]
                    for i,n in enumerate(labels):
                        feat=np.eye(128,dtype=np.float32)[i]
                        found.append(Face((100+i*155,110,105,130),feat,n,.83 if n else .25))
                else:
                    ok,frame=cap.read() if cap is not None and cap.isOpened() else (False,None)
                    if not ok:
                        valid=False; frame_view=None
                        if enrolling: enrolling=False; log('Capture interrompue')
                        else: a.deny('Camera indisponible',time.monotonic())
                    else:
                        frame=cv2.resize(frame,(640,480)); detector.setInputSize((640,480))
                        try:
                            _,raw=detector.detect(frame)
                            for f in ([] if raw is None else raw):
                                x,y,w,h=map(int,f[:4])
                                if w<80 or h<80:
                                    valid=False; found.append(Face((x,y,w,h),None)); continue
                                v=recognizer.feature(recognizer.alignCrop(frame,f)).reshape(-1).astype(np.float32)
                                norm=float(np.linalg.norm(v))
                                if norm<=1e-8 or not np.isfinite(v).all():
                                    valid=False; found.append(Face((x,y,w,h),None)); continue
                                v/=norm
                                name,score=match(v,gallery)
                                found.append(Face((x,y,w,h),v,name,score))
                        except cv2.error:
                            valid=False; found=[]
                        frame_view=frame
                faces=tracker.update(found)
                measured=time.monotonic()
                if enrolling:
                    if len(faces)==1 and valid and faces[0].feature is not None and measured-last_sample>=.45:
                        # Évite de mélanger deux personnes durant l'inscription.
                        if samples and float(samples[0] @ faces[0].feature)<.50:
                            samples=[]; log('Visage change : collecte recommencee')
                        samples.append(faces[0].feature.copy()); last_sample=measured
                        if len(samples)>=15:
                            arr=np.asarray(samples,dtype=np.float32)
                            try:
                                with (DATA/(name_input+'.npy')).open('xb') as out: np.save(out,arr)
                                gallery[name_input]=arr; log('Inscrit : '+name_input)
                            except OSError as ex: log('Echec inscription : '+str(ex))
                            enrolling=False; samples=[]
                    elif len(faces)>1: samples=[] 
                elif a.camera_needed:
                    a.observe(faces,measured,valid)
                if frame_view is not None and not args.demo:
                    for f in faces:
                        x,y,w,h=f.box; label=f'ID {f.id} '+(f.name or 'Inconnu')
                        if enrolling: label='Inscription'
                        color=(80,220,110) if f.name else (50,80,250)
                        cv2.rectangle(frame_view,(x,y),(x+w,y+h),color,2)
                        cv2.putText(frame_view,label,(max(0,x),max(20,y-10)),cv2.FONT_HERSHEY_SIMPLEX,.55,color,2)
            now=time.monotonic()
            # Confirmation après la dernière vérification, et jamais après expiration.
            if action=='allow':
                if a.confirm(now): log('Invite confirme pour cette visite')
            if action=='deny' and a.phase=='guest': a.deny('Invite refuse',now)
            if enrolling and now>=enroll_deadline: enrolling=False; samples=[]; log('Inscription expiree')
            if not a.camera_needed and not enrolling and (cap is not None or frame_view is not None or faces):
                close_camera()
            if a.phase!=last_phase:
                log({'idle':'En veille','approach':'Arrivee','scan':'Analyse du groupe','guest':'Confirmation invite','opening':'Acces virtuel autorise','entering':'Passage individuel','closing':'Fermeture','denied':a.reason,'retreat':'Depart des visiteurs'}[a.phase]); last_phase=a.phase
            phase=a.phase
            col=GREEN if phase in ('opening','entering','closing') else RED if phase in ('denied','retreat') else ORANGE if phase in ('scan','guest') else MUTED
            state={'idle':'En veille - camera eteinte','approach':'Approche de la porte','scan':'Analyse des visages','guest':'Autorisation invite requise','opening':'Ouverture de la porte','entering':'Entree individuelle','closing':'Fermeture automatique','denied':a.reason,'retreat':'Acces refuse - depart'}[phase]
            if enrolling: state=f'Inscription : {len(samples)}/15'
            if editing: state='Ajouter un resident'
            canvas.fill(BG)
            text('HOMEGUARD',24,16,30); text('AI / SMART ACCESS',245,28,16,BLUE)
            text('V6 | '+('MODE DEMO FICTIF' if args.demo else 'WEBCAM LOCALE'),905,26,14,MUTED)
            rect(PANEL,(20,66,760,650),14); rect(PANEL,(796,66,384,650),14)
            text('PLAN DE SURVEILLANCE',38,80,18); rect('#253e38',(36,112,728,586),10)
            rect('#414b52',(36,646,728,52)); line('#a8a99a',(40,672),(760,672),2)
            rect('#777d74',(365,420,110,226)); rect('#53665e',(72,130,660,300),5)
            room(80,138,240,155,'SALON','#52646e'); room(320,138,220,155,'CHAMBRE','#565d71'); room(540,138,184,284,'GARAGE','#4b5961'); room(80,293,240,129,'CUISINE','#666d61'); room(320,293,220,129,'ENTREE','#657077')
            rect('#82949b',(105,181,120,45),8); rect('#82949b',(105,222,45,42),8); rect('#354b55',(242,188,45,58),5)
            rect('#b0a9a0',(347,170,92,72),5); rect('#d1cbc1',(350,172,86,22),4); rect('#9ba7b1',(570,190,108,176),18); rect('#3e5462',(582,221,84,85),8)
            rect('#354b55',(105,331,180,25),5); rect('#b4a78e',(165,370,65,34),8)
            for x,z in [(64,470),(64,570),(735,474),(735,574),(260,555),(580,555)]:
                pg.draw.circle(canvas,'#37634e',(x,z),20); pg.draw.circle(canvas,'#508367',(x-5,z-5),11)
            rect(col,(324,450,192,180),7,2); text('ZONE DE CONTROLE',340,610,12,ORANGE)
            rect('#19242b',(388,414,64,14)); line('#c4a47c',(388,421),(388+64*(1-a.door),421-55*a.door),7)
            rect('#c3d2da' if a.camera_needed else '#52616b',(409,427,22,13),3); pg.draw.circle(canvas,'#273b4b',(420,433),4)
            rect('#0b141d',(464,379,88,39),7)
            for j,c in enumerate((GREEN,ORANGE,RED)):
                pg.draw.circle(canvas,c if c==col and int(now*4)%2==0 else '#34434d',(480+j*27,399),8)
            text('INTERPHONE',466,363,12,MUTED)
            for i,occupant in enumerate(a.inside[-6:]):
                person(110+(i%3)*75,252+(i//3)*85,occupant,GREEN)
            if a.people:
                for i,p in enumerate(a.people):
                    if not p.entered:
                        # Le premier avatar traverse au centre, le suivant attend à côté.
                        x=420 if p.y<475 else 420+(i-(len(a.people)-1)/2)*50
                        person(x,p.y,f'ID {p.id} '+(p.name or 'Invite'),col)
            elif phase=='scan' and faces:
                for i,f in enumerate(sorted(faces,key=lambda f:f.box[0])[:3]):
                    person(420+(i-(min(len(faces),3)-1)/2)*50,475,f'ID {f.id} '+(f.name or 'Inconnu'),GREEN if f.name else ORANGE)
            elif phase in ('approach','scan','denied','retreat'):
                person(420,a.approach_y,'Visiteur',col)
            if phase in ('denied','retreat') and 'arrivee tardive' in a.reason:
                person(515,555,'Non autorise',RED)
            text('CAMERA / INTERPHONE',812,80,18)
            rect('#0b141d',(812,112,352,250),8)
            if frame_view is not None and not args.demo:
                rgb=cv2.cvtColor(cv2.resize(frame_view,(352,250)),cv2.COLOR_BGR2RGB)
                canvas.blit(pg.surfarray.make_surface(np.swapaxes(rgb,0,1)),(812,112))
            elif args.demo and a.camera_needed:
                text('IMAGES FICTIVES',826,124,14,ORANGE)
                for i,f in enumerate(faces[:3]):
                    x=826+i*108; rect('#263744',(x,158,100,150),5); person(x+50,225,f'ID {f.id}',GREEN if f.name else RED)
                    text(f.name or 'Inconnu',x+6,285,14,TEXT,88)
            else:
                text('CAMERA EN VEILLE',875,215,18,MUTED)
            text(state,812,374,16,col,352)
            text('Porte : '+('ouverte' if a.door>.95 else 'fermee' if a.door<.05 else 'en mouvement'),812,398,14)
            text(f'Visages : {len(faces)} | Residents inscrits : {len(gallery)}',812,421,14,MUTED)
            if enrolling: text('Un seul visage - tourner doucement',812,441,14,BLUE)
            if phase=='guest':
                host=next((p.name for p in a.people if p.name),'Resident')
                text(f'{host}, confirmer votre invite ?',812,441,14,ORANGE,352)
            buttons.clear()
            button('Arrivee (A)','arrival',812,466,126,enabled=phase=='idle' and not enrolling and not editing)
            button('Inscrire (E)','enroll',944,466,116,enabled=not args.demo and phase=='idle' and not enrolling and not editing)
            button('Reset (R)','reset',1066,466,98)
            if editing:
                text('Nom : '+name_input,812,511,16,TEXT,352); text('Entree : valider | Echap : annuler',812,537,12,MUTED)
                text(enrollment_notice,812,557,12,RED,352)
            elif phase=='guest':
                button('Autoriser (Y)','allow',812,511,172,color='#285d49')
                button('Refuser (N)','deny',990,511,174,color='#72383e')
                text(f'{max(0,int(a.deadline-now))} s restantes - porte fermee',812,553,14,ORANGE)
            elif args.demo:
                text('Demo : 1 seul | 2 connus | 3 invite | 4 inconnus',812,511,12,MUTED)
                text(f'Scenario {demo_choice} | L : arrivee tardive',812,535,14,BLUE)
            else:
                text('JOURNAL LOCAL',812,511,14,BLUE)
            for i,(stamp,msg) in enumerate(list(history)[:4]):
                yy=583+i*27; text(stamp,812,yy,12,MUTED); text(msg,880,yy,12,TEXT,280)
            text('A : arrivee | E : inscription | R : reset | Echap : quitter',26,731,14,MUTED)
            text('Porte virtuelle uniquement',945,731,14,ORANGE)
            screen.blit(pg.transform.smoothscale(canvas,screen.get_size()),(0,0)); pg.display.flip()
    finally:
        close_camera(); pg.quit()

if __name__=='__main__':
    main()
