from django.db.models import Q
from rest_framework import permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.viewsets import ReadOnlyModelViewSet

from src.terceirizada.models import Terceirizada
from src.medicao_inicial.api.constants import STATUS_RELACAO_DRE_CODAE
from src.medicao_inicial.models import SolicitacaoMedicaoInicial

from ...api.serializers import (
    DiretoriaRegionalCompletaSerializer,
    DiretoriaRegionalLookUpSerializer,
    DiretoriaRegionalSimplissimaSerializer,
)
from ...models import DiretoriaRegional


class DiretoriaRegionalViewSet(ReadOnlyModelViewSet):
    lookup_field = "uuid"
    queryset = DiretoriaRegional.objects.all()
    serializer_class = DiretoriaRegionalCompletaSerializer


class DiretoriaRegionalSimplissimaViewSet(ReadOnlyModelViewSet):
    permission_classes = [permissions.AllowAny]
    lookup_field = "uuid"
    queryset = DiretoriaRegional.objects.all()
    serializer_class = DiretoriaRegionalSimplissimaSerializer

    def get_queryset(self):
        usuario = self.request.user

        if usuario.vinculo_atual and isinstance(
            usuario.vinculo_atual.instituicao, Terceirizada
        ):
            terceirizada = usuario.vinculo_atual.instituicao

            dres = DiretoriaRegional.objects.filter(
                lotes__terceirizada=terceirizada,
                lotes__contratos_do_lote__encerrado=False,
                lotes__contratos_do_lote__edital__uuid__in=terceirizada.editais,
            ).distinct()
            if self.request.query_params.get("com_medicoes", "").lower() == "true":
                return self._incluir_dres_com_medicoes(dres, terceirizada)
            return dres

        return DiretoriaRegional.objects.all()

    def _incluir_dres_com_medicoes(self, dres, terceirizada):
        dres_das_medicoes = SolicitacaoMedicaoInicial.objects.filter(
            rastro_terceirizada=terceirizada,
            status__in=STATUS_RELACAO_DRE_CODAE,
        ).values("escola__diretoria_regional")
        return DiretoriaRegional.objects.filter(
            Q(pk__in=dres.values("pk")) | Q(pk__in=dres_das_medicoes)
        )

    @action(detail=False, methods=["GET"], url_path="lista-completa")
    def lista_completa(self, request):
        response = {
            "results": DiretoriaRegionalLookUpSerializer(
                self.get_queryset(), many=True
            ).data
        }
        return Response(response)
