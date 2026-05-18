# Site L'Esperance du Perray

Site associatif administrable pour L'Espérance du Perray, prêt pour un lancement local puis une mise en ligne sur un hébergement Python.

## Fonctionnalites

- Site public responsive : accueil, pages éditorialisées, actualités, photothèque, bureau, compétitions, contact.
- Administration protégée : accueil, actualités, école de tir, compétitions, photothèque, bureau et documents.
- Gestion administrable des documents affichés en bas des pages.
- Upload d'images pour les actualités, le bureau, les compétitions, la photothèque et les bandeaux.
- Organigramme public du bureau et du conseil d'administration.
- Base SQLite locale initialisée automatiquement.
- Configuration par fichier `.env`.

## Lancement local

```powershell
cd D:\dev\tir-esperance-site
C:/Users/guene/AppData/Local/Programs/Python/Python313/python.exe -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python run.py
```

Le site est disponible sur `http://127.0.0.1:5000`.

Administration : `http://127.0.0.1:5000/admin`

Identifiants initiaux après première installation :

- utilisateur : `admin`
- mot de passe : `admin`

Change ces valeurs dans `.env` avant la première mise en ligne, puis supprime `data/site.db` si la base a déjà été initialisée avec les anciens identifiants.

## Mise en ligne

Pour un serveur Python classique :

```powershell
python -m pip install -r requirements.txt
waitress-serve --host=0.0.0.0 --port=8000 wsgi:app
```

Variables d'environnement recommandées :

- `SECRET_KEY` : longue chaîne aléatoire.
- `ADMIN_USERNAME` : identifiant admin.
- `ADMIN_PASSWORD` : mot de passe admin fort.
- `SITE_URL` : URL publique du site.

## Contenu initial récupéré

La première base reprend les rubriques principales du site existant : disciplines carabine/pistolet, école de tir, infos pratiques, compétitions, historique du club, coordonnées et trombinoscope du bureau.

Les pages de contenu ne sont pas éditables dans l'administration pour garder l'interface simple. Les contenus courants à modifier régulièrement sont les actualités, le bureau, les albums photo, l'école de tir et les documents téléchargeables.

## Prochaines améliorations utiles

- Édition des coordonnées du club depuis l'administration.
- Export statique possible pour hébergement sans backend.
