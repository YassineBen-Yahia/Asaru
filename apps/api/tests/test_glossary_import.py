def test_import_keeps_existing_entries_and_drops_scribd_only_entries():
    from scripts.import_curated_glossary import import_entries

    dataset = {
        "metadata": {"sources": [
            {"id": "open", "url": "https://example.test/open"},
            {"id": "scribd_799594827", "url": "https://example.test/scribd"},
        ]},
        "entries": [
            {"id": "TP001", "transcription": "elli estahaw metou", "arabe": "اللي استحوا ماتوا",
             "type": "proverbe", "traduction_equivalente": "Les gens sans gêne abusent.",
             "explication": "Une explication.", "reference_culturelle": "Un contexte.", "sources": ["open"]},
            {"id": "TP002", "transcription": "controle seulement", "arabe": "فحص",
             "type": "expression", "traduction_equivalente": "À exclure.",
             "explication": "Une explication.", "reference_culturelle": "Un contexte.",
             "sources": ["scribd_799594827"]},
        ],
    }

    entries = import_entries([{"id": "existing"}], dataset)

    assert [entry["id"] for entry in entries] == ["existing", "tp001_elli_estahaw_metou"]
    imported = entries[-1]
    assert imported["statut"] == "brouillon" and imported["valide_par"] is None
    assert imported["source"].endswith("https://example.test/open")
