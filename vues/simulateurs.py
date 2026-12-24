"""Calculs simples, faits par du code et non par le modèle de langage."""
from __future__ import annotations

import streamlit as st

from pme import calc
from vues.commun import proof


def da(amount: int) -> str:
    return f"{amount:,}".replace(",", "\u00a0") + "\u00a0DA"


st.title("Simulateurs")
st.markdown("Des estimations pour comparer vos options. Les calculs suivent les règles citées sous chaque résultat.")

impot, pret, sociale, vente = st.tabs(["Impôt forfaitaire (IFU)", "Financement", "CASNOS", "Prix de vente"])

with impot:
    activite = st.segmented_control("Activité", list(calc.ACTIVITES), default="Services et autres activités", required=True)
    ca = st.number_input("Chiffre d'affaires annuel prévu (DA)", 0, 100_000_000, 3_000_000, 100_000)
    r = calc.ifu(ca, activite)
    if not r.eligible:
        st.warning(
            f"Au-delà de {da(r.plafond)} par an, vous n'êtes plus dans ce régime. "
            "L'impôt se calcule alors sur votre bénéfice réel.",
            icon=":material/warning:",
        )
    else:
        with st.container(horizontal=True):
            st.metric("IFU à payer pour l'année", da(r.du))
            st.metric("Part du chiffre d'affaires", f"{r.du / ca:.1%}".replace(".", ",").replace("%", " %") if ca else "–")
        if r.calcule <= r.minimum:
            st.markdown(f"C'est le minimum annuel : {da(r.minimum)}, à payer en une seule fois au plus tard le 30 juin.")
        else:
            a, b, c = r.tranches
            st.markdown(f"En trois fois : {da(a)} au plus tard le 30 juin, {da(b)} du 1er au 15 septembre, {da(c)} du 1er au 15 décembre.")
        st.caption(
            "La première année, l'impôt se paie avec la déclaration définitive, au plus tard le 20 janvier suivant. "
            "Certaines activités sont exclues de l'IFU, comme la restauration classée, le bâtiment ou les agences de communication."
        )
    proof("ifu/taux-de-l-ifu", "ifu/minimum-d-ifu-a-payer", "ifu/payer-l-ifu-en-une-ou-trois-fois", "ifu/activites-exclues-de-l-ifu", "auto-entrepreneur/impot-et-plafond-de-l-auto-entrepreneur")

with pret:
    organisme = st.segmented_control("Organisme", ["NESDA (ex-ANSEJ)", "ANGEM"], default="NESDA (ex-ANSEJ)", required=True)
    nesda = organisme.startswith("NESDA")
    plafond = 10_000_000 if nesda else 1_000_000
    parts = calc.NESDA[st.selectbox("Votre situation", list(calc.NESDA))] if nesda else calc.ANGEM
    cout = st.number_input("Coût total du projet (DA)", 50_000, plafond, plafond * 6 // 10, 50_000, key=f"cout-{organisme}", help=f"Maximum {da(plafond)}")
    apport, agence, banque = calc.financement(cout, parts)
    with st.container(horizontal=True):
        st.metric(f"Votre apport ({parts[0]} %)", da(apport))
        st.metric(f"Prêt {organisme.split()[0]} sans intérêts ({parts[1]} %)", da(agence))
        st.metric(f"Crédit bancaire ({parts[2]} %)", da(banque))
    st.markdown(
        "Les prêts sont à rembourser. "
        + ("Les intérêts du crédit bancaire sont pris en charge à 100 %. " if banque else "")
        + ("Une formation à l'entrepreneuriat est obligatoire avant d'obtenir l'aide." if nesda else "Ce micro-crédit vise les personnes sans revenu ou au revenu irrégulier.")
    )
    if nesda:
        proof("financement/formules-de-financement-de-la-nesda", "financement/apport-personnel-demande-par-la-nesda", "financement/conditions-et-formation-nesda")
    else:
        proof("financement/micro-credit-angem-pour-creer-une-activite", "financement/conditions-et-parcours-du-micro-credit-angem")

with sociale:
    auto = st.toggle("J'ai la carte d'auto-entrepreneur")
    assiette = st.number_input("Assiette annuelle déclarée (DA)", 0, 20_000_000, 600_000, 50_000, help="Le revenu annuel sur lequel la cotisation est calculée.")
    retenue, cotisation = calc.casnos(assiette)
    with st.container(horizontal=True):
        st.metric("Cotisation annuelle", da(cotisation))
        if auto:
            st.metric("Ou forfait auto-entrepreneur, au choix", da(24_000))
    if retenue != assiette:
        limite = "minimum" if retenue > assiette else "maximum"
        st.markdown(f"Le calcul utilise l'assiette {limite} de 2026 : {da(retenue)}.")
    st.markdown("À payer au plus tard le 30 juin.")
    proof("social/montant-de-la-cotisation-casnos", "social/quand-payer-la-casnos", "auto-entrepreneur/casnos-de-l-auto-entrepreneur")

with vente:
    cout_unite = st.number_input("Coût de revient d'une unité (DA)", 1, 100_000_000, 800, 50, help="Matières, main-d'œuvre, transport, loyer et charges, ramenés à une unité.")
    marge = st.slider("Marge souhaitée, en part du prix de vente", 5, 80, 30, 5, format="%d %%")
    tva = st.segmented_control("TVA", [0, 9, 19], default=0, required=True, format_func=lambda t: "Pas de TVA (IFU)" if t == 0 else f"{t} %")
    ht, ttc, gain = calc.prix(cout_unite, marge, tva)
    with st.container(horizontal=True):
        st.metric("Prix à afficher" if not tva else "Prix toutes taxes comprises", da(ttc))
        if tva:
            st.metric("Prix hors taxe", da(ht))
        st.metric("Bénéfice brut par unité", da(gain))
    st.markdown(f"Calcul : {da(cout_unite)} ÷ (100 % − {marge} %). Comparez ensuite avec les prix du marché. L'impôt n'est pas déduit de ce bénéfice.")
    proof("regime-reel/taux-de-tva")
