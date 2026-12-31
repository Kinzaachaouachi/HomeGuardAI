
#include <Servo.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>

const int LED_VERTE = 2;
const int LED_ORANGE = 3;
const int LED_ROUGE = 4;

const int BOUTON_CAMERA = 5;
const int BOUTON_INVITE = 6;
const int BOUTON_MICRO = 7;

const int BUZZER = 8;
const int SERVO_PIN = 9;
const unsigned long CAMERA_DOUBLE_CLICK_MS = 600;

Servo porte;
LiquidCrystal_I2C lcd(0x27, 16, 2);

enum Etat {
  VEILLE,
  INSCRIPTION,
  ANALYSE,
  VOICE_INSCRIPTION,
  VOICE_ANALYSE,
  ATTENTE_INVITE,
  AUTORISE,
  REFUSE
};

Etat etat = VEILLE;

unsigned long debutEtat = 0;
unsigned long premierClic = 0;
unsigned long premierClicCamera = 0;
unsigned long premierClicMicro = 0;
bool clicEnAttente = false;
bool clicCameraEnAttente = false;
bool clicMicroEnAttente = false;

struct Bouton {
  int pin;
  bool stable;
  bool precedent;
  unsigned long changement;
};

Bouton camera = {5, LOW, LOW, 0};
Bouton invite = {6, LOW, LOW, 0};
Bouton micro = {7, LOW, LOW, 0};

// Detection des clics avec anti-rebond
bool clic(Bouton &b) {
  bool lecture = digitalRead(b.pin);

  if (lecture != b.precedent) {
    b.changement = millis();
    b.precedent = lecture;
  }

  if (millis() - b.changement >= 30 &&
      lecture != b.stable) {
    b.stable = lecture;
    return lecture == HIGH;
  }

  return false;
}

void afficher(const char* ligne1, const char* ligne2) {
  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print(ligne1);
  lcd.setCursor(0, 1);
  lcd.print(ligne2);
}

void leds(bool verte, bool orange, bool rouge) {
  digitalWrite(LED_VERTE, verte);
  digitalWrite(LED_ORANGE, orange);
  digitalWrite(LED_ROUGE, rouge);
}

void changerEtat(Etat nouveau) {
  etat = nouveau;
  debutEtat = millis();
  clicEnAttente = false;
  clicCameraEnAttente = false;
  clicMicroEnAttente = false;

  porte.write(0);
  leds(false, false, false);
  noTone(BUZZER);

  switch (etat) {
    case VEILLE:
      afficher("HomeGuard AI", "CAMERA ou MICRO");
      Serial.println("CAM_OFF");
      break;

    case INSCRIPTION:
      leds(false, true, false);
      afficher("Inscription", "Nom au terminal");
      Serial.println("ENROLL_REQUEST");
      break;

    case ANALYSE:
      leds(false, true, false);
      afficher("Camera active", "Analyse...");
      Serial.println("CAM_ON");
      break;

    case VOICE_INSCRIPTION:
      leds(false, true, false);
      afficher("Inscription voix", "Nom au terminal");
      Serial.println("VOICE_ENROLL_REQUEST");
      break;

    case VOICE_ANALYSE:
      leds(false, true, false);
      afficher("Verification", "Dites Bonjour");
      Serial.println("MIC_ON");
      break;

    case ATTENTE_INVITE:
      leds(false, true, false);
      afficher("Confirmer invite", "1=Oui / 2=Non");
      Serial.println("GUEST_PENDING");
      break;

    case AUTORISE:
      leds(true, false, false);
      porte.write(90);
      afficher("Acces autorise", "Bienvenue !");
      tone(BUZZER, 1200, 150);
      Serial.println("DOOR_OPEN");
      break;

    case REFUSE:
      leds(false, false, true);
      afficher("Acces refuse", "Porte fermee");
      tone(BUZZER, 450, 700);
      Serial.println("ACCESS_DENIED");
      break;
  }
}

void setup() {
  Serial.begin(9600);

  pinMode(LED_VERTE, OUTPUT);
  pinMode(LED_ORANGE, OUTPUT);
  pinMode(LED_ROUGE, OUTPUT);
  pinMode(BUZZER, OUTPUT);

  pinMode(BOUTON_CAMERA, INPUT);
  pinMode(BOUTON_INVITE, INPUT);
  pinMode(BOUTON_MICRO, INPUT);

  porte.attach(SERVO_PIN);
  lcd.init();
  lcd.backlight();

  changerEtat(VEILLE);

  Serial.println("HomeGuard AI READY");
  Serial.println("1: Resident");
  Serial.println("2: Deux residents");
  Serial.println("3: Resident + inconnu");
  Serial.println("4: Inconnu(s)");
  Serial.println("5: Arrivee tardive");
  Serial.println("0: Reset");
}

void loop() {
  unsigned long maintenant = millis();

  bool clicCamera = clic(camera);
  bool clicInvite = clic(invite);
  bool clicMicro = clic(micro);

  // Un clic simple active la camera; un double clic demande une inscription.
  if (clicCamera && etat == VEILLE) {
    clicMicroEnAttente = false;
    if (clicCameraEnAttente &&
        maintenant - premierClicCamera <= CAMERA_DOUBLE_CLICK_MS) {
      changerEtat(INSCRIPTION);
    } else {
      clicCameraEnAttente = true;
      premierClicCamera = maintenant;
    }
  }

  else if (clicMicro && etat == VEILLE) {
    clicCameraEnAttente = false;
    if (clicMicroEnAttente &&
        maintenant - premierClicMicro <= CAMERA_DOUBLE_CLICK_MS) {
      changerEtat(VOICE_INSCRIPTION);
    } else {
      clicMicroEnAttente = true;
      premierClicMicro = maintenant;
    }
  }

  if (clicCameraEnAttente &&
      etat == VEILLE &&
      maintenant - premierClicCamera > CAMERA_DOUBLE_CLICK_MS) {
    changerEtat(ANALYSE);
  }

  if (clicMicroEnAttente &&
      etat == VEILLE &&
      maintenant - premierClicMicro > CAMERA_DOUBLE_CLICK_MS) {
    changerEtat(VOICE_ANALYSE);
  }

  // Simulation des resultats de l'IA
  if (Serial.available()) {
    char commande = Serial.read();

    if (commande == '0') {
      changerEtat(VEILLE);
    }

    else if (commande == '5' &&
            (etat == AUTORISE ||
             etat == ATTENTE_INVITE)) {
      Serial.println("ARRIVEE_TARDIVE");
      changerEtat(ANALYSE);
    }

    else if (etat == ANALYSE || etat == VOICE_ANALYSE) {
      switch (commande) {
        case '1':
        case '2':
          changerEtat(AUTORISE);
          break;

        case '3':
          changerEtat(ATTENTE_INVITE);
          break;

        case '4':
          changerEtat(REFUSE);
          break;
      }
    }
  }

  // Bouton 2 : clic simple ou double
  if (etat == ATTENTE_INVITE) {

    if (maintenant - debutEtat >= 15000) {
      Serial.println("GUEST_TIMEOUT");
      changerEtat(REFUSE);
    }

    else {
      if (clicInvite) {
        if (!clicEnAttente) {
          clicEnAttente = true;
          premierClic = millis();
        }

        else if (millis() - premierClic <= 600) {
          Serial.println("GUEST_REJECTED");
          changerEtat(REFUSE);
        }
      }

      if (etat == ATTENTE_INVITE &&
          clicEnAttente &&
          millis() - premierClic > 600) {
        Serial.println("GUEST_ACCEPTED");
        changerEtat(AUTORISE);
      }
    }
  }

  // Clignotement LED verte
  if (etat == AUTORISE) {
    digitalWrite(LED_VERTE,
      ((millis() - debutEtat) / 250) % 2 == 0);

    // Fermeture automatique
    if (millis() - debutEtat >= 4000) {
      changerEtat(VEILLE);
    }
  }

  // Retour automatique en veille
  if (etat == REFUSE &&
      millis() - debutEtat >= 3000) {
    changerEtat(VEILLE);
  }

  if ((etat == ANALYSE || etat == VOICE_ANALYSE) &&
      millis() - debutEtat >= 20000) {
    changerEtat(VEILLE);
  }
}
