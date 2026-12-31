# HomeGuard AI

HomeGuard AI est une maquette d'access control combinee a une interface Pygame et a une simulation Arduino Uno/Wokwi.

- `main.py` est la simulation graphique initiale.
- `wokwi_camera_bridge.py` execute YuNet/SFace sur la webcam du PC et transmet uniquement une commande d'identite au sketch Uno.
- `sketch.ino` pilote les LED, les boutons, le LCD, le buzzer et le servo.
- `embedded/sketch.ino` est un prototype ESP32-S3 distinct et utilise un cablage different.

## Materiel principal : Arduino Uno

Le schema active de la maquette est `diagram.json`. Utiliser un Arduino Uno avec les composants suivants :

| Composant | Quantite | Valeur/remarque |
| --- | ---: | --- |
| Arduino Uno | 1 | Alimentation 5 V du circuit logique |
| Breadboard demi-taille | 1 | Rails positif (+) et negatif (-) utilises |
| LED verte, orange, rouge | 3 | Rouge : acces refuse ; orange : analyse/attente ; verte : autorise |
| Resistance 330 ohms | 3 | Une resistance en serie avec chaque LED |
| Resistance 10 kOhms | 3 | Pull-down des boutons CAMERA, INVITE et MICRO |
| Boutons poussoirs | 3 | Labels CAMERA, INVITE et MICRO |
| LCD 16 x 2 I2C | 1 | Adresse I2C `0x27` dans le firmware |
| Servo standard | 1 | Represente la serrure/porte |
| Buzzer | 1 | Piezoactif ou buzzer actif/passif compatible 5 V |
| Alimentation 5 V regulee | 1 | Necessaire pour un servo reel |
| Fils de raccordement | Selon besoin | Rouge = 5 V, noir = GND, couleur = signal |

## Preparation de la breadboard

1. Couper toute alimentation avant de realiser ou modifier les raccordements.
2. Connecter le rail positif rouge de la breadboard au **5 V** de l'Uno.
3. Connecter le rail negatif bleu de la breadboard au **GND** de l'Uno.
4. Relier tous les composants de masse a ce rail GND commun.
5. Verifier que les LED sont placees dans le bon sens : patte longue/anode sur la ligne de resistance, patte courte/cathode vers GND.

Dans `diagram.json`, les rails sont repartis ainsi :

- rail positif `bp.1` : 5 V depuis l'Uno
- rail positif `bp.4` : alimentation VCC du LCD I2C
- rail positif `bp.13` : alimentation V+ du servo dans la simulation
- rail negatif `bn.1` : GND depuis l'Uno

## LED d'etat

Chaque LED est placee en serie avec sa resistance avant d'aller a GND.

| LED | Broche Uno | Resistance | Anode / broche breadboard | Cathode |
| --- | --- | --- | --- | --- |
| Verte | D2 | R1 = 330 ohms | D2 -> ligne `1` -> R1 -> ligne `2` -> anode LED | Cathode -> `bn.3` |
| Orange | D3 | R2 = 330 ohms | D3 -> ligne `4` -> R2 -> ligne `5` -> anode LED | Cathode -> `bn.6` |
| Rouge | D4 | R3 = 330 ohms | D4 -> ligne `7` -> R3 -> ligne `8` -> anode LED | Cathode -> `bn.9` |

Etape par etape pour la LED verte :

1. Relier D2 de l'Uno a la ligne `1t` de la breadboard.
2. Relier la resistance R1 entre les lignes `1t` et `2t`.
3. Relier l'anode de la LED verte a la ligne `2t`.
4. Relier la cathode de la LED verte au rail GND `bn.3`.

Faire ensuite exactement la meme sequence pour l'orange sur D3 avec R2, puis pour la rouge sur D4 avec R3.

## Boutons poussoirs

Chaque bouton utilise une resistance externe de 10 kOhms en pull-down. Au repos, la resistance maintient l'entree a GND ; bouton appuye, l'entree est reliee au 5 V et passe a HIGH.

| Bouton | Connexion signal | Autre connexion |
| --- | --- | --- |
| CAMERA | D5 et une resistance de 10 kOhms vers GND | 5 V via le bouton |
| INVITE | D6 et une resistance de 10 kOhms vers GND | 5 V via le bouton |
| MICRO | D7 et une resistance de 10 kOhms vers GND | 5 V via le bouton |

Pour chaque bouton :

1. Raccorder une borne du bouton au rail 5 V.
2. Relier l'autre borne a D5 (CAMERA), D6 (INVITE) ou D7 (MICRO).
3. Relier cette meme borne du bouton a une resistance de 10 kOhms, puis l'autre patte de la resistance au rail GND.
4. Appuyer sur CAMERA dans l'etat VEILLE pour lancer une analyse.
5. Utiliser INVITE uniquement lorsqu'un invite demande confirmation : un clic simple refuse, un clic long apres attente accepte.
6. Cliquer sur MICRO pour verifier une voix avec la phrase fixe `Bonjour` ; faire un double clic sur MICRO pour inscrire une voix.

Au repos, D5, D6 et D7 sont LOW. Quand un bouton est appuye, l'entree correspondante devient HIGH.

## Buzzer

| Composant | Broche Uno | Masse |
| --- | --- | --- |
| Buzzer | D8 | GND |

- Raccorder la patte positive/signal du buzzer a D8.
- Raccorder la patte negative a `bn.30`, relie au GND.
- Si le buzzer est polarisé, respecter positif (+) et negatif (-).

## Servo de porte

Le firmware relie le signal du servo a D9 et utilise les angles 0 degres (fermee) et 90 degres (ouverte).

| Fil du servo | Broche/capacite |
| --- | --- |
| Signal | D9 |
| V+ | 5 V |
| GND | GND |

Pour Wokwi, le montage simule un raccordement 5 V direct.

Pour un montage reel :

1. Ne pas alimenter le servo depuis la broche 5 V de l'Uno pour un servo qui consomme un courant important.
2. Utiliser une alimentation 5 V continue stabilisee capable de fournir le courant de pointe du servo.
3. Relier la masse de l'alimentation du servo au GND de l'Uno.
4. Relier le fil signal du servo a D9 uniquement.
5. Ne pas relier les +5 V du servo directement a une broche de signal.
6. Ajouter un condensateur electrolitique approprie pres de l'alimentation du servo si le constructeur du servo le recommande.

La convention des couleurs est souvent marron/noir pour GND, rouge pour 5 V et orange/jaune/blanc pour le signal, mais verifier la fiche du servo avant montage.

## LCD 16 x 2 I2C

Le LCD I2C utilise l'adresse `0x27` et les broches I2C materielles de l'Arduino Uno.

| Broche LCD | Raccordement |
| --- | --- |
| GND | Rail GND |
| VCC | Rail 5 V |
| SDA | A4 / SDA |
| SCL | A5 / SCL |

Raccordements exacts dans `diagram.json` :

1. Relier `LCD GND` a `bn.18`, puis au GND.
2. Relier `LCD VCC` a `bp.4`, puis au 5 V.
3. Relier `LCD SDA` a A4 / SDA de l'Uno.
4. Relier `LCD SCL` a A5 / SCL de l'Uno.

Le potentiometre de contraste et la resistance du retroeclairage du montage LCD parallele ne sont pas requis avec ce module I2C. Si le module reel utilise une adresse differente, modifier l'adresse `0x27` dans la declaration du LCD de `sketch.ino`.

## Tableau complet des broches Uno

| Broche Uno | Composant | Sens |
| --- | --- | --- |
| D2 | LED verte/anode | Sortie |
| D3 | LED orange/anode | Sortie |
| D4 | LED rouge/anode | Sortie |
| D5 | Bouton CAMERA | Entree avec pull-down 10 kOhms |
| D6 | Bouton INVITE | Entree avec pull-down 10 kOhms |
| D7 | Bouton MICRO | Entree avec pull-down 10 kOhms |
| D8 | Buzzer | Sortie |
| D9 | Servo, signal | Sortie PWM |
| A4 / SDA | LCD SDA | I2C |
| A5 / SCL | LCD SCL | I2C |
| 5 V | LCD VCC | Alimentation 5 V |
| GND | LCD, LED, boutons, buzzer | Masse commune |

## Verification avant mise sous tension

1. Aucune patte de resistance n'est directement reliee au mauvais rail.
2. Les cathodes des trois LED sont reliees au GND.
3. Chaque bouton relie le 5 V a D5, D6 ou D7 lorsqu'il est appuye, et une resistance de 10 kOhms relie ce signal au GND.
4. LCD GND est relie au rail GND, VCC au 5 V, SDA a A4 et SCL a A5.
5. LCD VCC et rail positif utilisent 5 V.
6. Le fil du servo est sur D9, avec GND commun et une alimentation 5 V suffisante.
7. Le buzzer n'est pas alimente directement sans fil de masse.
8. Chaque entree de bouton est reliee au GND via 10 kOhms et ne recoit le 5 V qu'a travers le bouton appuye.

## Simulation avec Wokwi

1. Installer les dependances :

   ```powershell
   python -m pip install -r requirements.txt
   ```

2. Ouvrir le projet racine dans Wokwi pour VS Code. Les fichiers actifs sont `diagram.json`, `sketch.ino`, `firmware.hex` et `wokwi.toml`. Recompiler `sketch.ino` vers `firmware.hex` apres toute modification du firmware ; sinon Wokwi continuera d'executer le binaire precompile precedent.
3. Demarrer la simulation. Le moniteur serie doit afficher `9600 bauds`.
4. Le resultat doit commencer sur l'ecran `HomeGuard AI / CAMERA ou MICRO`.
5. Appuyer sur CAMERA. Le bridge sera appele par D5 et le sketch enverra `CAM_ON`.
6. Au resultat de l'IA :
   - `1` ou `2` : acces autorise, LED verte, servo a 90 degres pendant 4 secondes.
   - `3` : attendre la confirmation d'un invite.
   - `4` : acces refuse, LED rouge, buzzer actif pendant 700 ms.
   - `0` : retour immediat en veille.
7. Pour inviter : appuyer une fois sur INVITE pour refuser ; faire un clic simple suivi d'une attente de plus de 600 ms pour accepter.

## Pont webcam PC vers Arduino ou Wokwi

Le bridge ne transmet pas d'image. Il transmet uniquement les commandes `1`, `2`, `3` ou `4` sur la liaison serie.

1. Pour la reconnaissance faciale, inscrire un resident avec `python main_v6.py`, puis fermer cette application pour liberer la webcam. Cette etape n'est pas necessaire pour tester la reconnaissance vocale.
2. Pour Wokwi, lancer la simulation. Pour une carte reelle, connecter l'Uno et utiliser son port serie (COM7 sur la machine configuree ici).
3. Executer le bridge. Pour Wokwi :

   ```powershell
   python wokwi_camera_bridge.py
   ```

   Pour l'Uno reelle sur COM7 :

   ```powershell
   python wokwi_camera_bridge.py --serial COM7
   ```

4. Attendre le message de connexion. Un clic simple sur CAMERA lance la reconnaissance faciale apres 600 ms ; un double clic demande l'inscription d'un visage. MICRO lance ou inscrit la reconnaissance vocale.
5. Appuyer sur `Q` dans la fenetre webcam pour terminer.

Remplacer `COM7` par le port serie detecte si la carte utilise un autre port. Utiliser `--camera 1` pour selectionner une autre webcam.

Lors d'un double clic sur CAMERA, confirmer dans le terminal que la personne consent a l'enregistrement local, puis saisir son nom. Placer une seule personne devant la camera et tourner lentement le visage jusqu'a la collecte de 15 echantillons. Le profil `.npy` est enregistre dans `data/residents/faces/` et devient utilisable immediatement. Appuyer sur `Q` ou laisser expirer le delai de 60 secondes pour annuler.

### Reconnaissance vocale locale

Le bouton MICRO utilise le microphone du PC via le bridge Python, en simulation
Wokwi comme avec l'Uno reel. Un clic simple demande de prononcer `Bonjour`
pendant l'enregistrement de 1,5 seconde. Un double clic demande le consentement,
puis le nom du resident et cinq repetitions de `Bonjour`. Les empreintes MFCC
sont conservees localement dans `data/residents/voices/`; l'audio brut n'est pas
enregistre. Les profils faciaux sont separes dans `data/residents/faces/`.

Le notebook fourni entraine un classifieur de mots (commandes vocales), pas un
identificateur de locuteur. Le bridge reutilise donc son extraction MFCC en 130
valeurs et compare les repetitions de la phrase fixe. Cette correspondance est
experimentale et n'a pas ete calibree sur des voix de residents : ne l'utilisez
pas comme unique controle d'une serrure reelle. Les voix et profils faciaux sont
des donnees biometriques ; recueillir un consentement explicite et ne pas les
partager.

## Prototype ESP32-S3/S4 distinct

Le dossier `embedded/` contient un autre circuit ESP32-S3. Il ne doit pas etre raccorde avec le brochage Uno ci-dessus. Ouvrir uniquement `embedded/diagram.json` avec `embedded/sketch.ino`.

| Broche ESP32-S3 | Composant |
| --- | --- |
| GPIO4 | LED verte, resistance 220 ohms |
| GPIO5 | LED orange, resistance 220 ohms |
| GPIO6 | LED rouge, resistance 220 ohms |
| GPIO7 | Buzzer |
| GPIO8 | Signal servo |
| GPIO9 | Contact de porte, entree pull-up |
| GPIO10 | Bouton de confirmation, entree pull-up |
| 5 V | Servo V+ |
| GND | LED, buzzer, servo, contact et bouton |

Pour ce prototype :

1. Le contact doit etre branche a GND sur un cote et a GPIO9 sur l'autre.
2. Le bouton de confirmation doit avoir une patte sur GPIO10 et l'autre sur GND.
3. Les LED sont raccordees en serie avec une resistance 220 ohms avant GND.
4. Les commandes serie sont `r` resident, `u` inconnu, `n` aucun visage, `c` camera on/off et `x` reset.
5. Ajouter la bibliotheque ESP32Servo dans Wokwi si elle n'est pas deja disponible.
6. Le servo reste un montage de prototype ; ne pas lui donner 5 V d'une source non dimensionnee.
