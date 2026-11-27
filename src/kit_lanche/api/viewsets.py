import datetime

from django.db import transaction
from django_filters import rest_framework as filters
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAdminUser, IsAuthenticated
from rest_framework.response import Response
from rest_framework.status import HTTP_200_OK, HTTP_400_BAD_REQUEST
from rest_framework.viewsets import ModelViewSet
from xworkflows import InvalidTransitionError

from ...core.models import DiaSuspensaoAtividades
from ...dados_comuns import constants
from ...dados_comuns.constants import PayloadVariaveis
from ...dados_comuns.mixins.serializer_context import DataSolicitacaoContextMixin
from ...dados_comuns.permissions import (
    PermissaoParaRecuperarObjeto,
    PermissaoParaRecuperarSolicitacaoUnificada,
    UsuarioCODAEGestaoAlimentacao,
    UsuarioDiretoriaRegional,
    UsuarioEmpresaGenerico,
    UsuarioEscolaTercTotal,
)
from ...dados_comuns.utils import (
    eh_dia_util,
    obter_dias_uteis_apos,
    queryset_por_data,
)
from ...inclusao_alimentacao.api.viewsets import (
    CodaeAutoriza,
    CodaeQuestionaTerceirizadaResponde,
    DREValida,
    EscolaIniciaCancela,
    TerceirizadaTomaCiencia,
)
from ...relatorios.relatorios import (
    relatorio_kit_lanche_passeio,
    relatorio_kit_lanche_passeio_cei,
    relatorio_kit_lanche_passeio_cemei,
    relatorio_kit_lanche_unificado,
)
from .. import models
from ..api.validators import nao_deve_ter_mais_solicitacoes_que_alunos
from ..filters import KitLancheFilter
from ..models import (
    SolicitacaoKitLancheAvulsa,
    SolicitacaoKitLancheCEIAvulsa,
    SolicitacaoKitLancheCEMEI,
    SolicitacaoKitLancheUnificada,
)
from ..utils import (
    KitLanchePagination,
    cancela_solicitacao_kit_lanche_unificada,
    filtra_solicitacoes_por_busca,
    prepara_solicitacoes_listagem_similares,
    prepara_solicitacoes_listagem_similares_cemei,
)
from .serializers import (
    serializers,
    serializers_create,
    serializers_create_cei,
    serializers_listagem,
)


class KitLancheViewSet(ModelViewSet):
    lookup_field = "uuid"
    queryset = models.KitLanche.objects.all().order_by("nome")
    serializer_class = serializers.KitLancheSerializer
    pagination_class = KitLanchePagination
    filter_backends = (filters.DjangoFilterBackend,)
    filterset_class = KitLancheFilter

    def get_queryset(self):
        queryset = models.KitLanche.objects.all()
        user = self.request.user

        if user.tipo_usuario in ["escola", "diretoriaregional"]:
            instituicao = user.vinculo_atual.instituicao
            queryset = queryset.filter(edital__uuid__in=instituicao.editais)
            if user.tipo_usuario == "escola" and not instituicao.eh_cemei:
                queryset = queryset.filter(tipos_unidades=instituicao.tipo_unidade)
            elif user.tipo_usuario == "escola" and instituicao.eh_cemei:
                queryset = queryset.filter(
                    tipos_unidades__iniciais__in=[
                        constants.TIPO_UNIDADE_CEI_DIRET,
                        constants.TIPOS_UNIDADE_ESCOLAR.EMEI.value,
                    ]
                ).distinct()
        return queryset

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        serializer = self.get_serializer(queryset, many=True)
        response_list = serializer.data
        return Response({"results": response_list})

    @action(detail=False, methods=["GET"], url_path="consulta-kits")
    def lista_kits_consulta(self, request):
        queryset = self.filter_queryset(self.get_queryset().order_by("id"))
        page = self.paginate_queryset(queryset)
        serializer = serializers.KitLancheConsultaSerializer(page, many=True)
        response = self.get_paginated_response(serializer.data)
        return response

    @action(detail=False, methods=["GET"], url_path="nome-existe")
    def valida_nome_kit_lanche(self, request):
        try:
            nome = request.query_params.get("nome").upper()
            edital = request.query_params.get("edital")
            tipos_unidades = request.query_params.getlist(
                PayloadVariaveis.TIPOS_UNIDADES.value
            )
            uuid = request.query_params.get("uuid")
            kit_lanche = self.queryset.distinct().get(
                nome=nome,
                edital__uuid=edital,
                tipos_unidades__uuid__in=tipos_unidades,
            )
            if str(kit_lanche.uuid) != uuid:
                return Response(
                    dict(
                        detail="Esse nome de kit lanche já existe para o edital e tipos de unidades selecionados"
                    ),
                    status=HTTP_200_OK,
                )
            else:
                return Response(dict(detail="Nome válido"), status=404)
        except models.KitLanche.DoesNotExist:
            return Response(dict(detail="Nome válido"), status=404)


class SolicitacaoKitLancheAvulsaViewSet(DataSolicitacaoContextMixin, ModelViewSet):
    lookup_field = "uuid"
    queryset = SolicitacaoKitLancheAvulsa.objects.all()
    serializer_class = serializers.SolicitacaoKitLancheAvulsaSerializer
    pagination_class = KitLanchePagination

    def get_permissions(self):
        if self.action in ["list"]:
            self.permission_classes = (IsAdminUser,)
        elif self.action in ["retrieve", "update"]:
            self.permission_classes = (IsAuthenticated, PermissaoParaRecuperarObjeto)
        elif self.action in ["create", "destroy"]:
            self.permission_classes = (UsuarioEscolaTercTotal,)
        return super(SolicitacaoKitLancheAvulsaViewSet, self).get_permissions()

    def get_serializer_class(self):
        if self.action in ["create", "update", "partial_update"]:
            return serializers_create.SolicitacaoKitLancheAvulsaCreationSerializer
        if self.action in ["list", "minhas_solicitacoes"]:
            return serializers.SolicitacaoKitLancheAvulsaSerializer
        return serializers.SolicitacaoKitLancheAvulsaSerializerLeve

    @action(
        detail=False,
        url_path=constants.SOLICITACOES_DO_USUARIO,
        permission_classes=(UsuarioEscolaTercTotal,),
    )
    def minhas_solicitacoes(self, request):
        usuario = request.user
        solicitacoes_kit_lanche = self.get_queryset().filter(
            criado_por=usuario,
            status=SolicitacaoKitLancheAvulsa.workflow_class.RASCUNHO,
        )
        page = self.paginate_queryset(solicitacoes_kit_lanche)
        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)

    #
    # IMPLEMENTAÇÃO DO FLUXO (PARTINDO DA ESCOLA)
    #

    @action(
        detail=True,
        methods=["patch"],
        url_path=constants.ESCOLA_INICIO_PEDIDO,
        permission_classes=(UsuarioEscolaTercTotal,),
    )
    def inicio_de_solicitacao(self, request, uuid=None):
        solicitacao_kit_lanche_avulsa = self.get_object()
        try:
            nao_deve_ter_mais_solicitacoes_que_alunos(solicitacao_kit_lanche_avulsa)

            solicitacao_kit_lanche_avulsa.inicia_fluxo(
                user=request.user,
            )
            serializer = self.get_serializer(solicitacao_kit_lanche_avulsa)
            return Response(serializer.data)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=HTTP_400_BAD_REQUEST,
            )
        except ValidationError as e:
            return Response(
                dict(detail=f"{str(e.detail[0])}"), status=HTTP_400_BAD_REQUEST
            )

    @action(
        detail=True,
        methods=["patch"],
        url_path=constants.DRE_VALIDA_PEDIDO,
        permission_classes=(UsuarioDiretoriaRegional,),
    )
    def diretoria_regional_valida_solicitacao(self, request, uuid=None):
        solicitacao_kit_lanche_avulsa = self.get_object()
        try:
            solicitacao_kit_lanche_avulsa.dre_valida(
                user=request.user,
            )
            serializer = self.get_serializer(solicitacao_kit_lanche_avulsa)
            return Response(serializer.data, status=HTTP_200_OK)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["patch"],
        url_path=constants.DRE_NAO_VALIDA_PEDIDO,
        permission_classes=(UsuarioDiretoriaRegional,),
    )
    def diretoria_regional_nao_valida(self, request, uuid=None):
        solicitacao_kit_lanche_avulsa = self.get_object()
        justificativa = request.data.get("justificativa", "")
        try:
            solicitacao_kit_lanche_avulsa.dre_nao_valida(
                user=request.user, justificativa=justificativa
            )
            serializer = self.get_serializer(solicitacao_kit_lanche_avulsa)
            return Response(serializer.data)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["patch"],
        url_path=constants.CODAE_QUESTIONA_PEDIDO,
        permission_classes=(UsuarioCODAEGestaoAlimentacao,),
    )
    def codae_questiona_solicitacao(self, request, uuid=None):
        solicitacao_kit_lanche_avulsa = self.get_object()
        observacao_questionamento_codae = request.data.get(
            "observacao_questionamento_codae", ""
        )
        try:
            solicitacao_kit_lanche_avulsa.codae_questiona(
                user=request.user, justificativa=observacao_questionamento_codae
            )
            serializer = self.get_serializer(solicitacao_kit_lanche_avulsa)
            return Response(serializer.data)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["patch"],
        url_path=constants.CODAE_AUTORIZA_PEDIDO,
        permission_classes=(UsuarioCODAEGestaoAlimentacao,),
    )
    def codae_autoriza_solicitacao(self, request, uuid=None):
        solicitacao_kit_lanche_avulsa = self.get_object()
        justificativa = request.data.get("justificativa", "")
        try:
            if (
                solicitacao_kit_lanche_avulsa.status
                == solicitacao_kit_lanche_avulsa.workflow_class.DRE_VALIDADO
            ):
                solicitacao_kit_lanche_avulsa.codae_autoriza(
                    user=request.user, justificativa=justificativa
                )
            else:
                solicitacao_kit_lanche_avulsa.codae_autoriza_questionamento(
                    user=request.user, justificativa=justificativa
                )
            serializer = self.get_serializer(solicitacao_kit_lanche_avulsa)
            return Response(serializer.data)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["patch"],
        url_path=constants.CODAE_NEGA_PEDIDO,
        permission_classes=(UsuarioCODAEGestaoAlimentacao,),
    )
    def codae_nega_solicitacao(self, request, uuid=None):
        solicitacao_kit_lanche_avulsa = self.get_object()
        justificativa = request.data.get("justificativa", "")
        try:
            if (
                solicitacao_kit_lanche_avulsa.status
                == solicitacao_kit_lanche_avulsa.workflow_class.DRE_VALIDADO
            ):
                solicitacao_kit_lanche_avulsa.codae_nega(
                    user=request.user, justificativa=justificativa
                )
            else:
                solicitacao_kit_lanche_avulsa.codae_nega_questionamento(
                    user=request.user, justificativa=justificativa
                )
            serializer = self.get_serializer(solicitacao_kit_lanche_avulsa)
            return Response(serializer.data)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["patch"],
        url_path=constants.TERCEIRIZADA_RESPONDE_QUESTIONAMENTO,
        permission_classes=(UsuarioEmpresaGenerico,),
    )
    def terceirizada_responde_questionamento(self, request, uuid=None):
        solicitacao_kit_lanche_avulsa = self.get_object()
        justificativa = request.data.get("justificativa", "")
        resposta_sim_nao = request.data.get("resposta_sim_nao", False)
        try:
            solicitacao_kit_lanche_avulsa.terceirizada_responde_questionamento(
                user=request.user,
                justificativa=justificativa,
                resposta_sim_nao=resposta_sim_nao,
            )
            serializer = self.get_serializer(solicitacao_kit_lanche_avulsa)
            return Response(serializer.data)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["patch"],
        url_path=constants.TERCEIRIZADA_TOMOU_CIENCIA,
        permission_classes=(UsuarioEmpresaGenerico,),
    )
    def terceirizada_toma_ciencia(self, request, uuid=None):
        solicitacao_kit_lanche_avulsa = self.get_object()
        try:
            solicitacao_kit_lanche_avulsa.terceirizada_toma_ciencia(
                user=request.user,
            )
            serializer = self.get_serializer(solicitacao_kit_lanche_avulsa)
            return Response(serializer.data)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["patch"],
        url_path=constants.ESCOLA_CANCELA,
        permission_classes=(UsuarioEscolaTercTotal,),
    )
    def escola_cancela_solicitacao(self, request, uuid=None):
        justificativa = request.data.get("justificativa", "")
        solicitacao_kit_lanche_avulsa = self.get_object()
        try:
            solicitacao_kit_lanche_avulsa.cancelar_pedido(
                user=request.user, justificativa=justificativa
            )
            serializer = self.get_serializer(solicitacao_kit_lanche_avulsa)
            return Response(serializer.data)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=HTTP_400_BAD_REQUEST,
            )

    def destroy(self, request, *args, **kwargs):
        solicitacao_kit_lanche_avulsa = self.get_object()
        if solicitacao_kit_lanche_avulsa.pode_excluir:
            return super().destroy(request, *args, **kwargs)
        else:
            return Response(
                dict(
                    detail=constants.StringsValidationErrors.EXCLUSAO_SOMENTE_RASCUNHO.value
                ),
                status=status.HTTP_403_FORBIDDEN,
            )

    @action(detail=True, url_path=constants.RELATORIO, methods=["get"])
    def relatorio(self, request, uuid=None):
        return relatorio_kit_lanche_passeio(request, solicitacao=self.get_object())

    @action(
        detail=True,
        methods=["patch"],
        url_path=constants.MARCAR_CONFERIDA,
        permission_classes=(IsAuthenticated,),
    )
    def terceirizada_marca_inclusao_como_conferida(self, request, uuid=None):
        solicitacao_kit_lanche_avulsa: SolicitacaoKitLancheAvulsa = self.get_object()
        solicitacao_kit_lanche_avulsa.terceirizada_conferiu_gestao = True
        solicitacao_kit_lanche_avulsa.save()
        serializer = self.get_serializer(solicitacao_kit_lanche_avulsa)
        return Response(serializer.data)


class SolicitacaoKitLancheUnificadaViewSet(DataSolicitacaoContextMixin, ModelViewSet):
    lookup_field = "uuid"
    queryset = SolicitacaoKitLancheUnificada.objects.all()
    serializer_class = serializers.SolicitacaoKitLancheUnificadaSerializer

    def get_permissions(self):
        if self.action in ["list"]:
            self.permission_classes = (IsAdminUser,)
        elif self.action in ["retrieve", "update"]:
            self.permission_classes = (
                IsAuthenticated,
                PermissaoParaRecuperarSolicitacaoUnificada,
            )
        elif self.action in ["create", "destroy"]:
            self.permission_classes = (UsuarioDiretoriaRegional,)
        return super(SolicitacaoKitLancheUnificadaViewSet, self).get_permissions()

    def get_serializer_class(self):
        if self.action in ["create", "update", "partial_update"]:
            return serializers_create.SolicitacaoKitLancheUnificadaCreationSerializer
        return serializers.SolicitacaoKitLancheUnificadaSerializer

    @action(
        detail=False,
        url_path=f"{constants.PEDIDOS_CODAE}/{constants.FILTRO_PADRAO_PEDIDOS}",
        permission_classes=(UsuarioCODAEGestaoAlimentacao,),
    )
    def solicitacoes_codae(self, request, filtro_aplicado=constants.SEM_FILTRO):
        usuario = request.user
        codae = usuario.vinculo_atual.instituicao
        solicitacoes_unificadas = codae.solicitacoes_unificadas(filtro_aplicado)
        if request.query_params.get("diretoria_regional"):
            dre_uuid = request.query_params.get("diretoria_regional")
            solicitacoes_unificadas = solicitacoes_unificadas.filter(
                rastro_dre__uuid=dre_uuid
            )
        if request.query_params.get("lote"):
            lote_uuid = request.query_params.get("lote")
            solicitacoes_unificadas = solicitacoes_unificadas.filter(
                rastro_lote__uuid=lote_uuid
            )
        serializer = self.get_serializer(solicitacoes_unificadas, many=True)
        return Response({"results": serializer.data})

    @action(
        detail=False,
        url_path=f"{constants.PEDIDOS_TERCEIRIZADA}/{constants.FILTRO_PADRAO_PEDIDOS}",
        permission_classes=(UsuarioEmpresaGenerico,),
    )
    def solicitacoes_terceirizada(self, request, filtro_aplicado=constants.SEM_FILTRO):
        usuario = request.user
        terceirizada = usuario.vinculo_atual.instituicao
        solicitacoes_unificadas = (
            terceirizada.solicitacoes_unificadas_das_minhas_escolas(filtro_aplicado)
        )
        page = self.paginate_queryset(solicitacoes_unificadas)
        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)

    @action(
        detail=False,
        url_path=constants.SOLICITACOES_DO_USUARIO,
        permission_classes=(UsuarioDiretoriaRegional,),
    )
    def minhas_solicitacoes(self, request):
        usuario = request.user
        solicitacoes_unificadas = SolicitacaoKitLancheUnificada.get_pedidos_rascunho(
            usuario
        )
        page = self.paginate_queryset(solicitacoes_unificadas)
        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)

    @action(detail=True, url_path=constants.RELATORIO, methods=["get"])
    def relatorio(self, request, uuid=None):
        return relatorio_kit_lanche_unificado(request, solicitacao=self.get_object())

    #
    # IMPLEMENTAÇÃO DO FLUXO (PARTINDO DA DRE)
    #

    @action(
        detail=True,
        url_path=constants.DRE_INICIO_PEDIDO,
        methods=["patch"],
        permission_classes=(UsuarioDiretoriaRegional,),
    )
    def inicio_de_solicitacao(self, request, uuid=None):
        solicitacao_unificada = self.get_object()
        try:
            with transaction.atomic():
                solicitacao_unificada = (
                    self.get_queryset()
                    .select_for_update(of=("self",))
                    .get(pk=solicitacao_unificada.pk)
                )
                if (
                    solicitacao_unificada.status
                    != solicitacao_unificada.workflow_class.RASCUNHO
                ):
                    raise InvalidTransitionError("Solicitação já foi iniciada.")
                solicitacoes_unificadas = solicitacao_unificada.dividir_por_lote()
                for solicitacao_unificada in solicitacoes_unificadas:
                    solicitacao_unificada.inicia_fluxo(user=request.user)
                serializer = self.get_serializer(solicitacoes_unificadas, many=True)
                return Response(serializer.data)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        url_path=constants.CODAE_AUTORIZA_PEDIDO,
        methods=["patch"],
        permission_classes=(UsuarioCODAEGestaoAlimentacao,),
    )
    def codae_autoriza(self, request, uuid=None):
        solicitacao_unificada = self.get_object()
        justificativa = request.data.get("justificativa", "")
        try:
            if (
                solicitacao_unificada.status
                == solicitacao_unificada.workflow_class.CODAE_A_AUTORIZAR
            ):
                solicitacao_unificada.codae_autoriza(user=request.user)
            else:
                solicitacao_unificada.codae_autoriza_questionamento(
                    user=request.user, justificativa=justificativa
                )
            serializer = self.get_serializer(solicitacao_unificada)
            return Response(serializer.data)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        url_path=constants.CODAE_NEGA_PEDIDO,
        methods=["patch"],
        permission_classes=(UsuarioCODAEGestaoAlimentacao,),
    )
    def codae_nega_solicitacao(self, request, uuid=None):
        solicitacao_unificada = self.get_object()
        justificativa = request.data.get("justificativa", "")
        try:
            if (
                solicitacao_unificada.status
                == solicitacao_unificada.workflow_class.CODAE_A_AUTORIZAR
            ):
                solicitacao_unificada.codae_nega(
                    user=request.user, justificativa=justificativa
                )
            else:
                solicitacao_unificada.codae_nega_questionamento(
                    user=request.user, justificativa=justificativa
                )
            serializer = self.get_serializer(solicitacao_unificada)
            return Response(serializer.data)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["patch"],
        url_path=constants.CODAE_QUESTIONA_PEDIDO,
        permission_classes=(UsuarioCODAEGestaoAlimentacao,),
    )
    def codae_questiona_solicitacao(self, request, uuid=None):
        solicitacao_unificada = self.get_object()
        observacao_questionamento_codae = request.data.get(
            "observacao_questionamento_codae", ""
        )
        try:
            solicitacao_unificada.codae_questiona(
                user=request.user, justificativa=observacao_questionamento_codae
            )
            serializer = self.get_serializer(solicitacao_unificada)
            return Response(serializer.data)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        url_path=constants.TERCEIRIZADA_TOMOU_CIENCIA,
        methods=["patch"],
        permission_classes=(UsuarioEmpresaGenerico,),
    )
    def terceirizada_toma_ciencia(self, request, uuid=None):
        solicitacao_unificada = self.get_object()
        try:
            solicitacao_unificada.terceirizada_toma_ciencia(
                user=request.user,
            )
            serializer = self.get_serializer(solicitacao_unificada)
            return Response(serializer.data)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["patch"],
        url_path=constants.TERCEIRIZADA_RESPONDE_QUESTIONAMENTO,
        permission_classes=(UsuarioEmpresaGenerico,),
    )
    def terceirizada_responde_questionamento(self, request, uuid=None):
        solicitacao_unificada = self.get_object()
        justificativa = request.data.get("justificativa", "")
        resposta_sim_nao = request.data.get("resposta_sim_nao", False)
        try:
            solicitacao_unificada.terceirizada_responde_questionamento(
                user=request.user,
                justificativa=justificativa,
                resposta_sim_nao=resposta_sim_nao,
            )
            serializer = self.get_serializer(solicitacao_unificada)
            return Response(serializer.data)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=HTTP_400_BAD_REQUEST,
            )

    def _cancelar_escolas_unificada(
        self, solicitacao_unificada, escolas_selecionadas, usuario, justificativa
    ):
        """Marca as escolas selecionadas como canceladas em solicitação unificada."""
        novos_cancelamentos = 0
        for escola_quantidade in solicitacao_unificada.escolas_quantidades.filter(
            cancelado=False
        ):
            if str(escola_quantidade.escola.uuid) in escolas_selecionadas:
                escola_quantidade.cancelado = True
                escola_quantidade.cancelado_justificativa = justificativa
                escola_quantidade.cancelado_em = datetime.datetime.now()
                escola_quantidade.cancelado_por = usuario
                escola_quantidade.save()
                novos_cancelamentos += 1
        if escolas_selecionadas and novos_cancelamentos == 0:
            raise InvalidTransitionError(
                "Escola(s) selecionada(s) já foram canceladas."
            )

    @action(
        detail=True,
        url_path=constants.DRE_CANCELA,
        methods=["patch"],
        permission_classes=(UsuarioDiretoriaRegional,),
    )
    def diretoria_regional_cancela(self, request, uuid=None):
        try:
            solicitacao_unificada = self.get_object()
            usuario = request.user
            justificativa = request.data.get("justificativa", "")
            escolas_selecionadas = request.data.get("escolas_selecionadas", "")
            with transaction.atomic():
                solicitacao_unificada = (
                    self.get_queryset()
                    .select_for_update(of=("self",))
                    .get(pk=solicitacao_unificada.pk)
                )
                if (
                    solicitacao_unificada.status
                    == solicitacao_unificada.workflow_class.DRE_CANCELOU
                ):
                    raise InvalidTransitionError("Solicitação já está cancelada")
                solicitacao_unificada.checa_se_pode_cancelar(solicitacao_unificada.data)
                self._cancelar_escolas_unificada(
                    solicitacao_unificada,
                    escolas_selecionadas,
                    usuario,
                    justificativa,
                )
                cancela_solicitacao_kit_lanche_unificada(
                    solicitacao_unificada, usuario, justificativa
                )
                serializer = self.get_serializer(solicitacao_unificada)
                return Response(serializer.data)

        except ValidationError as e:
            return Response(dict(detail=str(e.detail[0])), status=HTTP_400_BAD_REQUEST)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        url_path=constants.ESCOLA_CANCELA,
        methods=["patch"],
        permission_classes=(UsuarioEscolaTercTotal,),
    )
    def escola_cancela(self, request, uuid=None):
        DIAS_PARA_CANCELAR = 2
        usuario = request.user
        justificativa = request.data.get("justificativa", "")
        solicitacao_unificada = self.get_object()
        dia_antecedencia = datetime.date.today() + datetime.timedelta(
            days=DIAS_PARA_CANCELAR
        )
        try:
            with transaction.atomic():
                solicitacao_unificada = (
                    self.get_queryset()
                    .select_for_update(of=("self",))
                    .get(pk=solicitacao_unificada.pk)
                )
                data_do_evento = solicitacao_unificada.data

                if data_do_evento <= dia_antecedencia:
                    return Response(
                        dict(
                            detail=f"Só pode cancelar com no mínimo {DIAS_PARA_CANCELAR} dia(s) de antecedência"
                        ),
                        status=HTTP_400_BAD_REQUEST,
                    )

                sol_unificada_escola = solicitacao_unificada.escolas_quantidades.filter(
                    escola__uuid=usuario.vinculo_atual.instituicao.uuid
                ).first()
                if not sol_unificada_escola or sol_unificada_escola.cancelado:
                    raise InvalidTransitionError(
                        "Solicitação já está cancelada para esta escola."
                    )
                sol_unificada_escola.cancelado = True
                sol_unificada_escola.cancelado_justificativa = justificativa
                sol_unificada_escola.cancelado_em = datetime.datetime.now()
                sol_unificada_escola.cancelado_por = usuario
                sol_unificada_escola.save()
                cancela_solicitacao_kit_lanche_unificada(
                    solicitacao_unificada, usuario, justificativa
                )
                serializer = self.get_serializer(solicitacao_unificada)
                return Response(serializer.data)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=HTTP_400_BAD_REQUEST,
            )

    def destroy(self, request, *args, **kwargs):
        solicitacao_kit_lanche_unificada = self.get_object()
        if solicitacao_kit_lanche_unificada.pode_excluir:
            return super().destroy(request, *args, **kwargs)
        else:
            return Response(
                dict(
                    detail=constants.StringsValidationErrors.EXCLUSAO_SOMENTE_RASCUNHO.value
                ),
                status=status.HTTP_403_FORBIDDEN,
            )

    @action(
        detail=True,
        methods=["patch"],
        url_path=constants.MARCAR_CONFERIDA,
        permission_classes=(IsAuthenticated,),
    )
    def terceirizada_marca_inclusao_como_conferida(self, request, uuid=None):
        solicitacao_kit_lanche_unificado: SolicitacaoKitLancheUnificada = (
            self.get_object()
        )
        try:
            solicitacao_kit_lanche_unificado.terceirizada_conferiu_gestao = True
            solicitacao_kit_lanche_unificado.save()
            serializer = self.get_serializer(solicitacao_kit_lanche_unificado)
            return Response(serializer.data)
        except Exception as e:
            return Response(
                dict(detail=f"Erro ao marcar solicitação como conferida: {e}"),
                status=status.HTTP_400_BAD_REQUEST,
            )


class SolicitacaoKitLancheCEIAvulsaViewSet(SolicitacaoKitLancheAvulsaViewSet):
    lookup_field = "uuid"
    queryset = SolicitacaoKitLancheCEIAvulsa.objects.all()
    pagination_class = KitLanchePagination

    def get_serializer_class(self):
        if self.action in ["create", "update", "partial_update"]:
            return (
                serializers_create_cei.SolicitacaoKitLancheCEIAvulsaCreationSerializer
            )
        if self.action in ["list", "minhas_solicitacoes", "solicitacoes_terceirizadas"]:
            return serializers.SolicitacaoKitLancheCEIAvulsaSerializer
        return serializers.SolicitacaoKitLancheCEIAvulsaSerializerLeve

    @action(
        detail=False,
        url_path=f"{constants.PEDIDOS_TERCEIRIZADA}/{constants.FILTRO_PADRAO_PEDIDOS}",
        permission_classes=(UsuarioEmpresaGenerico,),
    )
    def solicitacoes_terceirizadas(self, request, filtro_aplicado="sem_filtro"):
        usuario = request.user
        terceirizadas = usuario.vinculo_atual.instituicao
        kit_lanches_avulso = (
            terceirizadas.solicitacoes_kit_lanche_cei_das_minhas_escolas_a_validar(
                filtro_aplicado
            )
        )
        page = self.paginate_queryset(kit_lanches_avulso)
        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)

    @action(
        detail=False,
        url_path=constants.SOLICITACOES_DO_USUARIO,
        permission_classes=(UsuarioEscolaTercTotal,),
    )
    def minhas_solicitacoes(self, request):
        usuario = request.user
        solicitacoes_unificadas = self.get_queryset().filter(
            criado_por=usuario,
            status=SolicitacaoKitLancheAvulsa.workflow_class.RASCUNHO,
        )
        page = self.paginate_queryset(solicitacoes_unificadas)
        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)

    @action(detail=True, url_path=constants.RELATORIO, methods=["get"])
    def relatorio(self, request, uuid=None):
        return relatorio_kit_lanche_passeio_cei(request, solicitacao=self.get_object())

    @action(
        detail=True,
        methods=["patch"],
        url_path=constants.MARCAR_CONFERIDA,
        permission_classes=(IsAuthenticated,),
    )
    def terceirizada_marca_inclusao_como_conferida(self, request, uuid=None):
        solicitacao_kit_lanche_cei_avulsa: SolicitacaoKitLancheCEIAvulsa = (
            self.get_object()
        )
        try:
            solicitacao_kit_lanche_cei_avulsa.terceirizada_conferiu_gestao = True
            solicitacao_kit_lanche_cei_avulsa.save()
            serializer = self.get_serializer(solicitacao_kit_lanche_cei_avulsa)
            return Response(serializer.data)
        except Exception as e:
            return Response(
                dict(detail=f"Erro ao marcar solicitação como conferida: {e}"),
                status=status.HTTP_400_BAD_REQUEST,
            )


class SolicitacaoKitLancheCEMEIViewSet(
    ModelViewSet,
    CodaeAutoriza,
    CodaeQuestionaTerceirizadaResponde,
    DREValida,
    EscolaIniciaCancela,
    TerceirizadaTomaCiencia,
):
    lookup_field = "uuid"
    queryset = SolicitacaoKitLancheCEMEI.objects.all()
    permission_classes = (IsAuthenticated,)
    pagination_class = KitLanchePagination

    def get_serializer_class(self):
        if self.action in ["create", "update", "partial_update"]:
            return serializers_create.SolicitacaoKitLancheCEMEICreateSerializer
        if self.action == "retrieve":
            return serializers.SolicitacaoKitLancheCEMEIRetrieveSerializer
        return serializers.SolicitacaoKitLancheCEMEISerializer

    def get_permissions(self):
        if self.action in ["list"]:
            self.permission_classes = (UsuarioEscolaTercTotal,)
        elif self.action in ["retrieve", "update"]:
            self.permission_classes = (IsAuthenticated, PermissaoParaRecuperarObjeto)
        elif self.action in ["create", "destroy"]:
            self.permission_classes = (UsuarioEscolaTercTotal,)
        return super(SolicitacaoKitLancheCEMEIViewSet, self).get_permissions()

    def get_queryset(self):
        queryset = SolicitacaoKitLancheCEMEI.objects.all()
        user = self.request.user
        if user.tipo_usuario == "escola":
            queryset = queryset.filter(escola=user.vinculo_atual.instituicao)
        if user.tipo_usuario == "diretoriaregional":
            queryset = queryset.filter(rastro_dre=user.vinculo_atual.instituicao)
        if "status" in self.request.query_params:
            queryset = queryset.filter(
                status=self.request.query_params.get("status").upper()
            )
        return queryset

    def destroy(self, request, *args, **kwargs):
        solicitacao_kit_lanche_cemei = self.get_object()
        if not solicitacao_kit_lanche_cemei.pode_excluir:
            return Response(
                dict(
                    detail=constants.StringsValidationErrors.EXCLUSAO_SOMENTE_RASCUNHO.value
                ),
                status=status.HTTP_403_FORBIDDEN,
            )
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, url_path=constants.RELATORIO, methods=["get"])
    def relatorio(self, request, uuid=None):
        return relatorio_kit_lanche_passeio_cemei(
            request, solicitacao=self.get_object()
        )


class SolicitacaoKitLanchePainelViewSet(viewsets.GenericViewSet):
    lookup_field = "uuid"
    permission_classes = (IsAuthenticated,)
    pagination_class = KitLanchePagination

    def get_permissions(self):
        if self.action == "solicitacoes_diretoria_regional":
            self.permission_classes = (UsuarioDiretoriaRegional,)
        elif self.action == "solicitacoes_codae":
            self.permission_classes = (UsuarioCODAEGestaoAlimentacao,)
        return super().get_permissions()

    @action(
        detail=False,
        url_path=f"{constants.PEDIDOS_DRE}/{constants.FILTRO_PADRAO_PEDIDOS}",
    )
    def solicitacoes_diretoria_regional(self, request, filtro_aplicado="sem_filtro"):
        return self._processar_painel(request, filtro_aplicado, visao="dre")

    @action(
        detail=False,
        url_path=f"{constants.PEDIDOS_CODAE}/{constants.FILTRO_PADRAO_PEDIDOS}",
    )
    def solicitacoes_codae(self, request, filtro_aplicado="sem_filtro"):
        return self._processar_painel(request, filtro_aplicado, visao="codae")

    def _processar_painel(self, request, filtro_aplicado, visao):
        prazo = request.query_params.get("prazo", "").upper()
        instituicao = request.user.vinculo_atual.instituicao
        querysets = self._base_querysets(filtro_aplicado, instituicao, visao)
        querysets = self._aplicar_filtros(querysets, request)
        objetos, escolas, totais = self._classificar_por_prioridade(querysets, prazo)
        objetos = sorted(objetos, key=lambda obj: (obj.data, str(obj.uuid)))
        page = self.paginate_queryset(objetos)
        uuids = [obj.uuid for obj in page]
        objetos_pagina = self._objetos_da_pagina(uuids)
        resultados = self._serializar_pagina(objetos_pagina, uuids, request)
        response = self.get_paginated_response(resultados)
        if prazo in escolas:
            escolas_solicitantes = len(escolas[prazo])
        else:
            escolas_solicitantes = len(set().union(*escolas.values()))
        response.data["escolas_solicitantes"] = escolas_solicitantes
        response.data["totais"] = totais
        return response

    def _base_querysets(self, filtro_aplicado, instituicao, visao):
        modelos = [
            SolicitacaoKitLancheAvulsa,
            SolicitacaoKitLancheCEIAvulsa,
            SolicitacaoKitLancheCEMEI,
        ]
        querysets = []
        for modelo in modelos:
            queryset = queryset_por_data(filtro_aplicado, modelo)
            if visao == "dre":
                queryset = queryset.filter(
                    escola__in=instituicao.escolas.all(),
                    status=modelo.workflow_class.DRE_A_VALIDAR,
                )
            else:
                queryset = queryset.filter(
                    status__in=[
                        modelo.workflow_class.DRE_VALIDADO,
                        modelo.workflow_class.TERCEIRIZADA_RESPONDEU_QUESTIONAMENTO,
                    ]
                )
            querysets.append(queryset)
        return querysets

    def _aplicar_filtros(self, querysets, request):
        query_params = request.query_params
        if query_params.get("lote"):
            lote_uuid = query_params.get("lote")
            querysets = [qs.filter(rastro_lote__uuid=lote_uuid) for qs in querysets]
        if query_params.get("diretoria_regional"):
            dre_uuid = query_params.get("diretoria_regional")
            querysets = [qs.filter(rastro_dre__uuid=dre_uuid) for qs in querysets]
        if query_params.get("busca"):
            busca = query_params.get("busca")
            querysets = [filtra_solicitacoes_por_busca(qs, busca) for qs in querysets]
        return querysets

    def _objetos_da_pagina(self, uuids):
        objetos = {}
        avulsa = SolicitacaoKitLancheAvulsa.objects.filter(uuid__in=uuids)
        cei = SolicitacaoKitLancheCEIAvulsa.objects.filter(uuid__in=uuids)
        cemei = SolicitacaoKitLancheCEMEI.objects.filter(uuid__in=uuids)
        avulsa = list(avulsa)
        cei = list(cei)
        cemei = list(cemei)
        prepara_solicitacoes_listagem_similares(avulsa, SolicitacaoKitLancheAvulsa)
        prepara_solicitacoes_listagem_similares(cei, SolicitacaoKitLancheCEIAvulsa)
        prepara_solicitacoes_listagem_similares_cemei(cemei)
        for obj in avulsa + cei + cemei:
            objetos[obj.uuid] = obj
        return objetos

    def _serializar_pagina(self, objetos, uuids, request):
        resultados_por_uuid = {}
        grupos = [
            (
                SolicitacaoKitLancheAvulsa,
                serializers_listagem.SolicitacaoKitLancheAvulsaListagemSerializer,
            ),
            (
                SolicitacaoKitLancheCEIAvulsa,
                serializers_listagem.SolicitacaoKitLancheCEIAvulsaListagemSerializer,
            ),
            (
                SolicitacaoKitLancheCEMEI,
                serializers_listagem.SolicitacaoKitLancheCEMEIListagemSerializer,
            ),
        ]
        for modelo, serializer_class in grupos:
            objs_modelo = [objetos[u] for u in uuids if isinstance(objetos[u], modelo)]
            if objs_modelo:
                data = serializer_class(
                    objs_modelo, many=True, context={"request": request}
                ).data
                for obj, item in zip(objs_modelo, data):
                    resultados_por_uuid[obj.uuid] = item
        return [resultados_por_uuid[u] for u in uuids]

    def _classificar_por_prioridade(self, querysets, prazo):
        objetos = []
        escolas = {"PRIORITARIO": set(), "LIMITE": set(), "REGULAR": set()}
        totais = {"PRIORITARIO": 0, "LIMITE": 0, "REGULAR": 0}
        cache_dias = {}
        avulsa, cei, cemei = querysets
        avulsa = avulsa.select_related(
            "escola", "escola__tipo_unidade", "solicitacao_kit_lanche"
        )
        cei = cei.select_related(
            "escola", "escola__tipo_unidade", "solicitacao_kit_lanche"
        )
        cemei = cemei.select_related("escola", "escola__tipo_unidade")
        for queryset in [avulsa, cei, cemei]:
            for obj in queryset.iterator():
                escola = obj.escola
                if escola.id not in cache_dias:
                    cache_dias[escola.id] = (
                        DiaSuspensaoAtividades.get_dias_com_suspensao_escola(
                            escola, constants.PRIORITARIO
                        ),
                        DiaSuspensaoAtividades.get_dias_com_suspensao_escola(
                            escola, constants.LIMITE_INFERIOR
                        ),
                        DiaSuspensaoAtividades.get_dias_com_suspensao_escola(
                            escola, constants.LIMITE_SUPERIOR
                        ),
                    )
                prioridade = self._calcular_prioridade(obj.data, cache_dias[escola.id])
                if prioridade in totais:
                    escolas[prioridade].add(escola.id)
                    totais[prioridade] += 1
                    if not prazo or prioridade == prazo:
                        objetos.append(obj)
        return objetos, escolas, totais

    def _calcular_prioridade(self, data_pedido, dias_suspensao):
        if data_pedido is None:
            return "VENCIDO"
        hoje = datetime.date.today()
        dias_prioritario, dias_inferior, dias_superior = dias_suspensao
        minimo_dias_para_pedido = obter_dias_uteis_apos(
            hoje, constants.PRIORITARIO + dias_prioritario
        )
        dias_uteis_limite_inferior = obter_dias_uteis_apos(
            hoje, constants.LIMITE_INFERIOR + dias_inferior
        )
        dias_uteis_limite_superior = obter_dias_uteis_apos(
            hoje, constants.LIMITE_SUPERIOR + dias_superior
        )
        ultimo_dia_util = self._ultimo_dia_util(data_pedido)
        if ultimo_dia_util and minimo_dias_para_pedido >= ultimo_dia_util >= hoje:
            return "PRIORITARIO"
        if (
            ultimo_dia_util
            and dias_uteis_limite_superior >= data_pedido >= dias_uteis_limite_inferior
        ):
            return "LIMITE"
        if ultimo_dia_util and ultimo_dia_util >= dias_uteis_limite_superior:
            return "REGULAR"
        return "VENCIDO"

    def _ultimo_dia_util(self, data):
        data_retorno = data
        if data_retorno:
            while not eh_dia_util(data_retorno):
                data_retorno -= datetime.timedelta(days=1)
            if isinstance(data_retorno, datetime.datetime):
                return data_retorno.date()
        return data_retorno
