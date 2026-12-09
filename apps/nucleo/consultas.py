from django.db import models


class ConsultaDeEmpresa(models.QuerySet):
    def para_empresa(self, empresa):
        return self.filter(empresa=empresa)


class ConsultaPorFinca(ConsultaDeEmpresa):
    """Filtra por empresa y, si el rol lo exige, solo por las fincas asignadas.

    ``campo_finca`` es el campo que apunta a la finca ("pk" en Finca, "finca" en los
    modelos que cuelgan de una finca).
    """

    campo_finca = "finca"

    def para_membresia(self, membresia):
        consulta = self.filter(empresa_id=membresia.empresa_id)
        if membresia.ve_todas_las_fincas:
            return consulta
        return consulta.filter(**{f"{self.campo_finca}__in": membresia.ids_fincas_accesibles()})


class ConsultaDeRegistros(ConsultaPorFinca):
    """Registros de un animal: el alcance se decide con la finca del animal."""

    campo_finca = "animal__finca"
