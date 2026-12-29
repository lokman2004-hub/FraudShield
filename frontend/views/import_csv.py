import streamlit as st

from frontend.components.layout import panel
from frontend.components.tables import batch_detail
from frontend.utils.formatters import CATEGORIES, number
from frontend.utils.validation import InvalidCSV, preview


def render():
    with panel("upload"):
        st.subheader("Fichier de transactions")
        st.write("Déposez un fichier CSV UTF-8 séparé par des virgules.")
        st.caption(
            "Limites par défaut de FastAPI · 10 Mio et 50 000 lignes de données. La configuration du serveur peut différer."
        )
        upload = st.file_uploader(
            "Sélectionner un fichier CSV",
            type=["csv"],
            key="csv_input",
        )
        with st.expander("Colonnes et catégories acceptées"):
            st.markdown("""
- `cc_num` · chiffres, zéros initiaux conservés
- `trans_date_trans_time` · AAAA-MM-JJ HH:MM:SS, sans fuseau
- `amt` · montant en USD entre 0 et 10¹⁵ avec point décimal
- `category` · catégorie Sparkov, en minuscules
- `trans_num` · facultatif, facilite la détection des doublons

Les autres colonnes, dont `is_fraud`, sont ignorées par le moteur.
""")
            st.code(", ".join(CATEGORIES), language=None, wrap_lines=True)
            st.caption(
                f"Limite du sélecteur Streamlit · {st.get_option('server.maxUploadSize')} Mio. Seul le serveur détermine si le lot est admissible."
            )
        if not upload:
            return
        st.text(f"{upload.name} · {number(upload.size)} octets")
        data = upload.getvalue()
        try:
            with st.spinner("Contrôle local des lignes…"):
                count, rows = preview(data)
        except InvalidCSV as exc:
            st.error(str(exc))
            return
        st.success(
            f"Contrôle local terminé · {number(count)} ligne(s) avec les champs attendus."
        )
        st.caption("Aperçu limité à cinq achats, sans identifiant de carte.")
        st.dataframe(rows, hide_index=True, width="stretch")
        st.info(
            "FastAPI validera le fichier et identifiera les doublons lors de l’import. Les contrôles locaux ne consultent pas la base."
        )
        if count > 50000 or upload.size > 10 * 1024 * 1024:
            st.warning(
                "Ce fichier dépasse au moins une limite par défaut du serveur. Privilégiez des lots chronologiques plus petits."
            )
        if st.button("Lancer l’analyse", type="primary", icon=":material/play_arrow:"):
            # Si ce nouvel envoi échoue, ne pas réafficher le bilan du précédent.
            st.session_state.pop("last_import", None)
            with st.spinner("Validation définitive et analyse des transactions…"):
                result = st.session_state.api.upload(data)
            st.session_state.last_import = (upload.file_id, result)
    last = st.session_state.get("last_import")
    if last and last[0] == upload.file_id:
        with panel("result"):
            st.success("Import enregistré.")
            batch_detail(last[1])


render()
