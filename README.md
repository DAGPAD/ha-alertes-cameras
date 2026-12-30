# Sécurité maison pour Home Assistant

L'alarme, les détecteurs de fumée, la simulation de présence et les alertes de tes caméras Reolink, réglés sur une seule page dans le menu de Home Assistant, sans YAML.

![Page de réglage, avec des appareils d'exemple](images/page.png)

## Alarme

Chaque bloc s'active séparément. Tout est éteint au départ.

| Bloc | Ce qu'il fait |
|---|---|
| Départ | Active le mode Absent quand tous les habitants sont partis, et éteint la télé, les lumières et les prises que tu choisis |
| Arrivée | Désactive l'alarme quand un habitant rentre, et met chaque volet à la position choisie, par exemple seulement s'il fait jour. S'il fait nuit, allume les lumières choisies |
| Nuit | À l'heure choisie, active l'alarme et ferme les volets, sauf si une pièce est encore occupée |
| Matin | Au premier mouvement, désactive l'alarme, ouvre les volets, allume tes appareils et lance une radio |
| Déclenchement | Quand l'alarme sonne : sirènes, lumières, clignotement, boutons, notification et une photo de chaque caméra |

Si l'alarme refuse de s'activer ou de se désactiver, tu reçois une notification critique. Avec Alarmo, elle nomme la porte restée ouverte.

La notification d'une intrusion a trois boutons : **Voir la caméra**, **Couper la sirène** et **Fausse alerte**, qui désactive l'alarme. Les deux derniers demandent de déverrouiller l'iPhone, et ne marchent que pour l'alerte en cours. Le bouton **Essayer la notification et les photos** montre le résultat sans toucher à l'alarme.

L'onglet montre aussi tes automatisations qui utilisent déjà l'alarme, pour couper celles que tu remplaces.

## Fumée

Choisis tes détecteurs, puis autant de sirènes, de lumières et de volets que tu veux. Ce bloc marche même si l'alarme est désactivée ou les alertes des caméras en pause. Il complète tes détecteurs et ne les remplace pas : si Home Assistant est arrêté, seule leur propre sirène sonne.

## Présence

Quand la maison est vide, l'appli allume tes lampes et ta télé et bouge tes volets, à des horaires un peu différents chaque jour. En mode **Automatique**, elle démarre avec l'alarme et s'arrête quand tu la désactives.

**Qui commande les volets ?**

- Pendant la simulation, c'est elle. Le bloc Nuit ne ferme pas un volet qu'elle garde ouvert.
- Quand tu rentres, c'est le bloc Arrivée.
- Si l'alarme sonne ou s'il y a de la fumée, la simulation ne touche plus à rien jusqu'à la fin de l'alerte.

**Tu utilisais l'intégration séparée « Simulation de présence » ?** Ne la supprime pas tout de suite. Ouvre l'onglet Présence et appuie sur **Reprendre mes réglages ici** : tes réglages sont copiés, puis l'ancienne est coupée. Tant qu'elle est active, rien ne bouge depuis cet onglet. Ses deux entités (mode et en cours) existent aussi ici, sous un autre nom.

## Caméras

Pour chaque caméra et chaque détection (personne, véhicule, animal, visiteur, mouvement…) :

- **Le niveau selon l'état de l'alarme.** Par exemple : rien quand l'alarme est désactivée, normale en mode Présent, critique en mode Absent.
- **Les heures et les jours** où l'alerte peut partir.
- **Le délai** entre deux alertes. Une alerte plus forte passe toujours.
- **La photo** jointe à la notification.

Le bouton **Tester** de chaque caméra envoie tout de suite une notification normale avec la photo du moment, même si l'alarme est désactivée ou les alertes en pause.

| Niveau | Sur le téléphone |
|---|---|
| Rien | Aucune notification |
| Discrète | Arrive sans bruit |
| Normale | Sonne comme une notification classique |
| Critique | Sonne même en silencieux. Sur Android, elle utilise le volume des alarmes |

## Éclairage

Pour chaque caméra, choisis les lumières à allumer quand elle voit quelqu'un, la durée, et le moment : la nuit, à certaines heures ou toujours. Elles restent allumées tant que quelqu'un est vu. Une lumière déjà allumée n'est jamais éteinte, et rien ne change si les sirènes ou le clignotement s'en servent.

## Appareils

Une notification te prévient quand une pile est faible, ou quand un détecteur, une sirène ou une caméra ne répond plus depuis 30 minutes. Les appareils sont trouvés tout seuls, et chacun peut être ignoré. Avec Zigbee2MQTT, active l'option **Disponibilité** : sans elle, Home Assistant ne sait pas qu'un appareil ne répond plus.

## Journal

L'onglet **Journal** montre les 50 derniers événements. Les alertes des caméras peuvent être mises en pause.

## Installation avec HACS

1. Dans HACS, ouvre le menu **⋮** en haut à droite, puis **Dépôts personnalisés**.
2. Colle `https://github.com/DAGPAD/ha-alertes-cameras`, choisis le type **Intégration**, puis ajoute-le.
3. Cherche **Sécurité maison** dans HACS et télécharge-le.
4. Redémarre Home Assistant.
5. Va dans **Paramètres → Appareils et services → Ajouter une intégration** et choisis **Sécurité maison**.
6. Ouvre **Sécurité maison** dans le menu de gauche, onglet **Réglages**, puis choisis les téléphones et l'alarme.

Il faut l'intégration Reolink de Home Assistant et l'appli Home Assistant sur chaque téléphone.

## Bon à savoir

- **Entrée et sortie :** pendant le délai de sortie, l'alarme compte comme désactivée. Pendant le délai d'entrée ou une sirène, elle garde le mode qu'elle avait.
- **Alarme injoignable :** le dernier mode connu est utilisé. S'il est inconnu, c'est le niveau le plus fort.
- **Caméra lente :** si la photo n'arrive pas en 5 secondes, l'alerte part sans photo.
- **Photos :** les 20 dernières sont gardées en mémoire, jusqu'au redémarrage de Home Assistant.
- **Automatisations :** l'interrupteur « Alertes des caméras » met les alertes des caméras en pause ou les réactive.
- **Code de l'alarme :** il est gardé dans Home Assistant et n'est jamais réaffiché.
- **Position inconnue :** si le téléphone d'un habitant n'a plus de position, l'alarme ne s'active pas toute seule.
- **Droits :** seul un administrateur peut changer les réglages.

## Développement

```
pip install pytest-homeassistant-custom-component
pytest
```
