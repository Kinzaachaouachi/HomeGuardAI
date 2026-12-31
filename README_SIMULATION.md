# Guide de simulation HomeGuard AI (sans materiel)

Ce guide permet de tester le projet sans Arduino Uno, breadboard, LED, LCD,
buzzer ni servo reels. Wokwi simule ces composants a partir de
[`diagram.json`](./diagram.json). Une webcam de PC n'est necessaire que pour
tester la reconnaissance faciale ou l'inscription d'un resident ; le
microphone du PC sert a la reconnaissance vocale et a l'inscription d'une voix.

## Prerequis

- Visual Studio Code
- L'extension Wokwi pour VS Code, avec l'acces Wokwi configure
- Python et les dependances du projet uniquement si vous testez le pont webcam/microphone

## Lancer Wokwi

1. Ouvrir le dossier racine du projet dans VS Code.
2. Ouvrir le projet avec l'extension Wokwi et demarrer la simulation.
   [`wokwi.toml`](./wokwi.toml) indique a Wokwi d'utiliser le firmware
   precompile [`firmware.hex`](./firmware.hex).
3. Ouvrir le moniteur serie Wokwi et selectionner **9600 bauds**.
4. L'ecran LCD virtuel doit afficher `HomeGuard AI` et `CAMERA ou MICRO`.
   Les LED, boutons, buzzer et servo affiches dans Wokwi sont virtuels.

Il n'est pas necessaire de raccorder ou de posseder le materiel physique. Si
vous modifiez [`sketch.ino`](./sketch.ino), recompilez-le vers `firmware.hex`
avant de relancer Wokwi ; le fichier `wokwi.toml` lance le HEX, pas directement
le fichier source.

## Tester les etats sans webcam

Laisser le pont webcam arrete. Le moniteur serie Wokwi peut envoyer directement
les commandes de test au sketch :

1. Cliquer une fois sur le bouton virtuel **CAMERA** et attendre environ
   600 ms. Le sketch entre en analyse et la LED orange s'allume.
2. Saisir une commande dans le moniteur serie :

   | Commande | Resultat attendu |
   | --- | --- |
   | `1` ou `2` | Acces autorise, LED verte, servo virtuel ouvert environ 4 secondes |
   | `3` | Attente de confirmation d'un invite |
   | `4` | Acces refuse, LED rouge et buzzer |
   | `0` | Retour immediat a l'etat de veille |

3. Pour tester une demande d'invite, envoyer `3`. Dans l'etat d'attente, un clic
   sur **INVITE** suivi d'une attente de plus de 600 ms accepte l'invite ; deux
   clics rapides la refusent.
4. Pour tester une arrivee tardive, envoyer `5` pendant l'autorisation ou
   l'attente d'un invite.

Le delai apres le clic CAMERA est intentionnel : il permet au sketch de faire la
difference entre un clic simple (analyse) et un double clic (inscription).
Dans ce test manuel, ne pas utiliser le double clic ; l'inscription requiert
le pont webcam decrit ci-dessous.

Le bouton **MICRO** suit la meme logique : un clic simple demande une
verification de la phrase `Bonjour` et un double clic demande l'inscription
d'une voix. Sans le pont, envoyer `1` ou `4` dans le moniteur serie pour simuler
respectivement une voix autorisee ou refusee.

## Tester le bridge webcam/microphone (optionnel)

Ces tests utilisent la webcam locale du PC, mais toujours sans carte ni
composant physique. Les images restent sur le PC ; le pont envoie au sketch
uniquement des commandes serie.

1. Creer et activer un environnement Python, puis installer les dependances :

   ```powershell
   python -m pip install -r requirements.txt
   ```

2. Pour tester la reconnaissance faciale, le dossier
   [`data/residents/faces`](./data/residents/faces) doit contenir au moins un
   profil `.npy`, a creer avec `python main_v6.py` (bouton **Inscrire** ou touche
   `E`). Ce n'est pas necessaire pour tester la reconnaissance vocale.
3. Demarrer Wokwi avant le pont, puis lancer le pont dans un second terminal a
   la racine du projet :

   ```powershell
   python .\wokwi_camera_bridge.py
   ```

   En mode Wokwi, ne pas ajouter `--serial COM7` : le pont utilise par defaut
   `rfc2217://localhost:4000`, configure dans [`wokwi.toml`](./wokwi.toml).
   Attendre le message de connexion avant d'appuyer sur CAMERA.

4. Un clic simple sur **CAMERA** ouvre la fenetre webcam et lance la
   reconnaissance. Pour une autre webcam, utiliser `--camera 1`.
5. Pour inscrire un nouveau resident, faire un double clic sur **CAMERA**
   lorsque le systeme est en veille. Dans le terminal du pont, confirmer le
   consentement de la personne puis saisir son nom. Garder une seule personne
   devant la camera et tourner lentement le visage jusqu'a la collecte des 15
   echantillons. Le profil est enregistre dans `data/residents/faces/` et devient
   utilisable sans redemarrer le pont. Appuyer sur `Q` dans la fenetre webcam
   pour annuler.
6. Pour inscrire une voix, double-cliquer sur **MICRO**, confirmer le
   consentement, saisir le nom du resident, puis appuyer sur Entree et dire
   `Bonjour` cinq fois comme le demande le terminal. Les MFCC sont conserves
   dans `data/residents/voices/`; l'audio brut n'est pas enregistre.
7. Cliquer sur **MICRO** et dire `Bonjour` lorsque le terminal l'indique. Le
   bridge compare la voix aux profils locaux et transmet `1` (autorise) ou `4`
   (refuse) au sketch.
8. Faire un clic simple sur CAMERA pour verifier que le nouveau profil est
   reconnu. Fermer le pont avec `Q` dans la fenetre webcam.

N'utiliser que des profils de personnes ayant consenti a l'enregistrement
local. Les profils de `data/residents/faces/` et `data/residents/voices/` sont
des donnees biometriques : ne pas les partager sans autorisation. La
reconnaissance vocale est experimentale et ne doit pas servir seule a proteger
une serrure reelle.

## Tests automatises

Les tests Python peuvent etre lances sans Wokwi ni materiel :

```powershell
python -m unittest discover -s tests
```

## Depannage

- **Le pont signale `Connection refused`** : demarrer la simulation Wokwi avant
  `wokwi_camera_bridge.py`. Le pont attend le serveur RFC2217 local sur le port
  4000.
- **La webcam ne s'ouvre pas** : verifier les autorisations camera de Windows,
  fermer toute autre application utilisant la webcam, ou essayer
  `--camera 1`.
- **Le pont indique qu'aucun profil resident n'est valide** : creer au moins
  un profil facial `.npy` local avec `main_v6.py`, puis relancer le pont.
- **Le double clic ne lance pas l'inscription** : s'assurer que le systeme est
  en veille, que le pont est connecte et que les deux clics sont espaces de
  moins de 600 ms.
- **Le microphone ne fonctionne pas** : installer les dependances avec
  `python -m pip install -r requirements.txt`, verifier les autorisations
  Windows du microphone et le peripherique d'entree selectionne.
