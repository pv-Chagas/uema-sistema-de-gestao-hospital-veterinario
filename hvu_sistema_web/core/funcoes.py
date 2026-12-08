"""Funções de banco de dados compartilhadas."""

from django.db.models.functions import Now


class AgoraUTC(Now):
    """Data e hora atual em UTC, para usar em ``db_default``.

    O Django grava as datas em UTC (USE_TZ = True). No MySQL, ``CURRENT_TIMESTAMP``
    devolve o horário do fuso do servidor, por isso usamos ``UTC_TIMESTAMP``.
    Nos demais bancos, vale o comportamento de ``Now()``, que já é UTC.
    """

    def as_mysql(self, compiler, connection, **extra_context):
        return self.as_sql(compiler, connection, template='UTC_TIMESTAMP(6)', **extra_context)
