"""
Envoi de la notification "Meteo du moment" au N+1 (partie VIII.5 et VIII.6
du memoire). Aucune donnee individuelle n'est jointe : seule la meteo
(intitule + niveau chiffre) figure dans le message.

Par defaut, aucun serveur SMTP n'est configure : l'application fonctionne en
mode "dry-run", qui journalise la notification dans notifications.log et
l'affiche dans la console plutot que de l'envoyer reellement. Pour activer
un envoi reel, definir les variables d'environnement suivantes avant de
lancer l'application :

    SF_SMTP_HOST, SF_SMTP_PORT, SF_SMTP_USER, SF_SMTP_PASSWORD

Le message est alors envoye via TLS, conformement a l'exigence de
chiffrement en transit (article 32 du RGPD, partie VIII.6).
"""
import os
import smtplib
import ssl
from datetime import datetime
from email.message import EmailMessage

import gauge_image

BASE_DIR = os.path.dirname(__file__)
LOG_PATH = os.path.join(BASE_DIR, "notifications.log")


def _contexte_ssl():
    """
    Construit le contexte TLS utilise pour l'envoi SMTP. Sur certaines
    installations de Python (notamment les paquets python.org sur macOS),
    le magasin de certificats racine du systeme n'est pas relie a Python
    par defaut, ce qui provoque une SSLCertVerificationError ("unable to
    get local issuer certificate") meme lorsque les identifiants SMTP sont
    corrects. On utilise donc explicitement le paquet certifi (livre avec
    l'application, voir requirements.txt), qui embarque son propre magasin
    de certificats racine a jour et fonctionne quelle que soit la
    configuration systeme. Si certifi n'est pas installe pour une raison
    quelconque, on retombe sur le magasin par defaut de Python.
    """
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def _smtp_configure():
    return all(
        os.environ.get(k) for k in ("SF_SMTP_HOST", "SF_SMTP_PORT", "SF_SMTP_USER", "SF_SMTP_PASSWORD")
    )


MENTION_NON_DIAGNOSTIC = (
    "Ce dispositif est une aide à la vigilance : il ne se substitue pas à "
    "votre jugement et n'a pas de valeur de diagnostic médical."
)


def envoyer_notification(email_n1, entite, classe_info, reference_anonyme, email_n1_secondaire=""):
    """
    email_n1 : adresse destinataire principale.
    email_n1_secondaire : adresse destinataire complementaire, facultative
        (chaine vide si non configuree en Espace Encadrant). Recoit une
        copie strictement identique du message, envoyee dans le meme appel
        SMTP (les deux adresses figurent dans l'en-tete "To"), plutot qu'un
        second envoi separe, pour eviter de dupliquer la journalisation et
        de solliciter deux fois le serveur SMTP pour une seule passation.
    """
    destinataires = [e for e in (email_n1, email_n1_secondaire) if e]

    sujet = f"Météo du moment — Réf. anonyme {reference_anonyme}"
    corps = (
        f"Entité : {entite}\n"
        f"Météo transmise : {classe_info['nom']} (niveau {classe_info['niveau']}/5)\n\n"
        f"{classe_info['description']}\n"
        f"{MENTION_NON_DIAGNOSTIC}\n\n"
        f"Ce message ne contient aucune donnée individuelle et n'est conservé "
        f"nulle part côté application une fois envoyé.\n"
    )

    if _smtp_configure():
        msg = EmailMessage()
        msg["Subject"] = sujet
        msg["From"] = os.environ["SF_SMTP_USER"]
        msg["To"] = ", ".join(destinataires)
        msg.set_content(corps)

        # Version HTML avec la jauge integree (image PNG en piece jointe
        # liee par Content-ID, jamais chargee depuis un serveur externe —
        # elle s'affiche donc meme si le client mail bloque les images
        # distantes, et ne fuite aucune requete vers l'exterieur).
        html = f"""\
<div style="font-family:Arial,Helvetica,sans-serif;color:#10233D;max-width:560px;">
  <p style="margin:0 0 4px;">Entité : {entite}</p>
  <p style="font-size:21px;font-weight:700;color:{classe_info['couleur']};margin:10px 0 2px;">
    {classe_info['nom']} (niveau {classe_info['niveau']}/5)
  </p>
  <img src="cid:jauge_meteo" width="480" alt="Jauge de niveau {classe_info['niveau']} sur 5"
       style="display:block;margin:10px 0 16px;max-width:100%;height:auto;">
  <p style="font-size:13px;color:#6B7A89;line-height:1.6;margin:0 0 8px;">{classe_info['description']}</p>
  <p style="font-size:12px;color:#6B7A89;line-height:1.6;margin:0 0 18px;font-style:italic;">{MENTION_NON_DIAGNOSTIC}</p>
  <p style="font-size:12px;color:#6B7A89;line-height:1.6;margin:0;">
    Ce message ne contient aucune donnée individuelle et n'est conservé nulle part
    côté application une fois envoyé (réf. anonyme {reference_anonyme}).
  </p>
</div>
"""
        msg.add_alternative(html, subtype="html")
        html_part = msg.get_payload()[-1]
        image_bytes = gauge_image.generer_image_jauge_pour_classe(classe_info)
        # Le header Content-ID doit etre encadre de chevrons (RFC 2045) pour
        # que la reference "cid:jauge_meteo" de l'HTML soit correctement
        # resolue par les clients mail ; sans les chevrons, l'image ne
        # s'affiche pas alors que le mail part sans erreur.
        html_part.add_related(image_bytes, maintype="image", subtype="png", cid="<jauge_meteo>")

        host = os.environ["SF_SMTP_HOST"]
        port = int(os.environ["SF_SMTP_PORT"])
        context = _contexte_ssl()
        with smtplib.SMTP(host, port) as server:
            server.starttls(context=context)
            server.login(os.environ["SF_SMTP_USER"], os.environ["SF_SMTP_PASSWORD"])
            server.send_message(msg)
        mode = "SMTP"
    else:
        mode = "DRY-RUN (aucun SMTP configuré, voir notifications.py)"

    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(f"[{datetime.now().isoformat(timespec='seconds')}] [{mode}] "
                f"À : {', '.join(destinataires)} | {sujet}\n")

    print(f"[notification][{mode}] -> {', '.join(destinataires)} : {sujet}")
    return mode
