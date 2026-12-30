# Alertes caméras pour Home Assistant

Choisis quand tes caméras Reolink t'envoient une alerte. Tout se règle sur une page dans le menu de Home Assistant, sans YAML.

![Page de réglage, avec des caméras d'exemple](images/page.png)

## Ce que tu peux régler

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

La page montre aussi les 50 dernières alertes et permet de tout mettre en pause.

## Installation avec HACS

1. Dans HACS, ouvre le menu **⋮** en haut à droite, puis **Dépôts personnalisés**.
2. Colle `https://github.com/DAGPAD/ha-alertes-cameras`, choisis le type **Intégration**, puis ajoute-le.
3. Cherche **Alertes caméras** dans HACS et télécharge-le.
4. Redémarre Home Assistant.
5. Va dans **Paramètres → Appareils et services → Ajouter une intégration** et choisis **Alertes caméras**.
6. Ouvre **Alertes caméras** dans le menu de gauche, onglet **Réglages**, puis choisis les téléphones et l'alarme.

Il faut l'intégration Reolink de Home Assistant et l'appli Home Assistant sur chaque téléphone.

## Bon à savoir

- **Entrée et sortie :** pendant le délai de sortie, l'alarme compte comme désactivée. Pendant le délai d'entrée ou une sirène, elle garde le mode qu'elle avait.
- **Alarme injoignable :** le dernier mode connu est utilisé. S'il est inconnu, c'est le niveau le plus fort.
- **Caméra lente :** si la photo n'arrive pas en 5 secondes, l'alerte part sans photo.
- **Photos :** les 20 dernières sont gardées en mémoire, jusqu'au redémarrage de Home Assistant.
- **Automatisations :** l'interrupteur « Alertes actives » met les alertes en pause ou les réactive.
- **Droits :** seul un administrateur peut changer les réglages.

## Développement

```
pip install pytest-homeassistant-custom-component
pytest
```
