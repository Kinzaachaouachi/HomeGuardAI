#include <ESP32Servo.h>
Servo door;
const int GREEN=4, ORANGE=5, RED=6, BUZZER=7, SERVO=8, CONTACT=9, CONFIRM=10;
int identity=0; // 0: none, 1: resident, 2: unknown; simulated input
bool camera=true, authorized=false, previousButton=false;
unsigned long openedAt=0;
void setup(){
 Serial.begin(115200);
 pinMode(GREEN,OUTPUT); pinMode(ORANGE,OUTPUT); pinMode(RED,OUTPUT); pinMode(BUZZER,OUTPUT);
 pinMode(CONTACT,INPUT_PULLUP); pinMode(CONFIRM,INPUT_PULLUP);
 door.attach(SERVO); door.write(0);
 Serial.println("S4 simulation: r=resident, u=unknown, n=none, c=camera off/on, x=reset");
}
void loop(){
 while(Serial.available()){
 char c=Serial.read();
 if(c=='r'||c=='u'||c=='n'){ identity=c=='r'?1:c=='u'?2:0; authorized=false; }
 if(c=='c'){camera=!camera; authorized=false;}
 if(c=='x'){identity=0;camera=true;authorized=false;}
 }
 bool contactOpen=digitalRead(CONTACT)==HIGH;
 bool button=digitalRead(CONFIRM)==LOW;
 if(button&&!previousButton&&camera&&identity!=0&&!contactOpen){authorized=true;openedAt=millis();}
 previousButton=button;
 if(authorized&&millis()-openedAt>=5000)authorized=false;
 bool alarm=contactOpen&&!authorized;
 door.write(authorized&&!alarm?90:0);
 digitalWrite(GREEN,!alarm&&camera&&identity==1);
 digitalWrite(ORANGE,!alarm&&(!camera||identity==2));
 digitalWrite(RED,alarm);
 if(alarm)tone(BUZZER,1200);else noTone(BUZZER);
 static int last=-1;
 int state=alarm?4:authorized?3:!camera?5:identity;
 if(state!=last){const char* names[]={"Surveillance","Resident: confirmer","Inconnu: confirmer","Acces confirme (5 s)","ALERTE ouverture non autorisee","Camera indisponible"};Serial.println(names[state]);last=state;}
 delay(20);
}
