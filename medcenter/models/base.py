class Entity:
    """A database row as an object. Subclasses name their TABLE, KEY and FIELDS."""
    TABLE = ""
    KEY = ""
    FIELDS = ()

    def __init__(self, row):
        for field in self.FIELDS:
            setattr(self, field, row[field])

    @classmethod
    def get(cls, key):
        from .. import db
        from ..exceptions import ValidationError
        row = db.one(f"SELECT * FROM {cls.TABLE} WHERE {cls.KEY} = ?", (key,))
        if row is None:
            raise ValidationError(f"{cls.__name__} {key} does not exist.")
        return cls(row)

    @classmethod
    def where(cls, clause="1", args=(), order=None):
        from .. import db
        sql = f"SELECT * FROM {cls.TABLE} WHERE {clause}" + (f" ORDER BY {order}" if order else "")
        return [cls(r) for r in db.query(sql, args)]
