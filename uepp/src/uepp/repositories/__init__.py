"""All database access, with SQLAlchemy. Import the function you need from its module, e.g.

    from uepp.repositories.documents import select_document

    with services.db.session() as session:        # one transaction
        document = select_document(session, scope, document_id)

select_* reads, save_* inserts or updates, update_* changes columns.
The tables are described in models.py. select_* returns dictionaries; runs.py returns IngestionRun objects.
Every function takes the tenant (directly or through a Scope).
"""
