from django.shortcuts import redirect
from django.views import View


class VistaRaiz(View):
    def get(self, request):
        if request.user.is_authenticated:
            return redirect("empresas:seleccionar")
        return redirect("cuentas:ingresar")
