import datetime

from django.db import transaction
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.permissions import IsAdminUser, IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet, ReadOnlyModelViewSet
from xworkflows import InvalidTransitionError

from src.dados_comuns import constants, services
from src.dados_comuns.constants import FORMATO_DATA_BRASILEIRO
from src.dados_comuns.mixins.serializer_context import DataSolicitacaoContextMixin
from src.dados_comuns.models import LogSolicitacoesUsuario
from src.dados_comuns.permissions import (
    PermissaoParaRecuperarObjeto,
    UsuarioCODAEGestaoAlimentacao,
    UsuarioDiretoriaRegional,
    UsuarioEmpresaGenerico,
    UsuarioEscolaTercTotal,
)
from src.inclusao_alimentacao.models import (
    GrupoInclusaoAlimentacaoNormal,
    InclusaoAlimentacaoContinua,
    InclusaoAlimentacaoDaCEI,
    InclusaoDeAlimentacaoCEMEI,
    MotivoInclusaoContinua,
    MotivoInclusaoNormal,
)
from src.inclusao_alimentacao.utils import (
    remove_medicao_programas_e_projetos_se_inclusao_inativa,
)
from src.relatorios.relatorios import (
    relatorio_inclusao_alimentacao_cei,
    relatorio_inclusao_alimentacao_cemei,
    relatorio_inclusao_alimentacao_continua,
    relatorio_inclusao_alimentacao_normal,
)

from .serializers import serializers, serializers_create

MSG_SOLICITACAO_JA_CANCELADA = "Solicitação já está cancelada"


# TODO: Mover as proximas classes para o devido lugar e injetar nos outros
# tipos de solicitação
class EscolaIniciaCancela:
    @action(
        detail=True,
        permission_classes=(UsuarioEscolaTercTotal,),
        methods=["patch"],
        url_path=constants.ESCOLA_INICIO_PEDIDO,
    )
    def inicio_de_pedido(self, request, uuid=None):
        obj = self.get_object()
        try:
            obj.inicia_fluxo(
                user=request.user,
            )
            serializer = self.get_serializer(obj)
            return Response(serializer.data)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=status.HTTP_400_BAD_REQUEST,
            )

    def valida_datas(self, obj, datas):
        if datas:
            for data in datas:
                data_obj = datetime.datetime.strptime(data, "%Y-%m-%d").date()
                obj.checa_se_pode_cancelar(data_obj)

    def _cancelar_ou_notificar_inclusoes(self, obj, datas, justificativa, user):
        """Decide cancelamento total ou parcial de inclusões dentro da transação."""
        if not hasattr(obj, "inclusoes"):
            obj.cancelar_pedido(user=user, justificativa=justificativa)
            return
        novas_datas_canceladas = obj.inclusoes.filter(
            data__in=datas, cancelado=False
        ).count()
        if datas and novas_datas_canceladas == 0:
            raise InvalidTransitionError("Data(s) selecionada(s) já foram canceladas.")
        total_canceladas = (
            obj.inclusoes.filter(cancelado=True).count() + novas_datas_canceladas
        )
        if total_canceladas == obj.inclusoes.count():
            obj.cancelar_pedido(user=user, justificativa=justificativa)
        else:
            services.enviar_email_ue_cancelar_pedido_parcialmente(obj)
        obj.inclusoes.filter(data__in=datas).update(
            cancelado_justificativa=justificativa, cancelado=True
        )

    @action(
        detail=True,
        permission_classes=(UsuarioEscolaTercTotal,),
        methods=["patch"],
        url_path=constants.ESCOLA_CANCELA,
    )
    def escola_cancela_pedido(self, request, uuid=None):
        obj = self.get_object()
        datas = request.data.get("datas", [])
        justificativa = request.data.get("justificativa", "")
        try:
            with transaction.atomic():
                obj = self.get_queryset().select_for_update(of=("self",)).get(pk=obj.pk)
                assert (  # nosec
                    obj.status != obj.workflow_class.ESCOLA_CANCELOU
                ), MSG_SOLICITACAO_JA_CANCELADA
                self.valida_datas(obj, datas)
                self._cancelar_ou_notificar_inclusoes(
                    obj, datas, justificativa, request.user
                )
                serializer = self.get_serializer(obj)
                return Response(serializer.data)
        except (InvalidTransitionError, AssertionError) as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=status.HTTP_400_BAD_REQUEST,
            )


class DREValida:
    @action(
        detail=True,
        permission_classes=(UsuarioDiretoriaRegional,),
        methods=["patch"],
        url_path=constants.DRE_VALIDA_PEDIDO,
    )
    def diretoria_regional_valida(self, request, uuid=None):
        obj = self.get_object()
        try:
            obj.dre_valida(user=request.user)
            serializer = self.get_serializer(obj)
            return Response(serializer.data)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        permission_classes=(UsuarioDiretoriaRegional,),
        methods=["patch"],
        url_path=constants.DRE_NAO_VALIDA_PEDIDO,
    )
    def diretoria_regional_nao_valida_pedido(self, request, uuid=None):
        obj = self.get_object()
        justificativa = request.data.get("justificativa", "")
        try:
            obj.dre_nao_valida(user=request.user, justificativa=justificativa)
            serializer = self.get_serializer(obj)
            return Response(serializer.data)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=status.HTTP_400_BAD_REQUEST,
            )


class CodaeAutoriza:
    @action(
        detail=True,
        permission_classes=(UsuarioCODAEGestaoAlimentacao,),
        methods=["patch"],
        url_path=constants.CODAE_NEGA_PEDIDO,
    )
    def codae_nega_pedido(self, request, uuid=None):
        obj = self.get_object()
        justificativa = request.data.get("justificativa", "")
        try:
            if obj.status == obj.workflow_class.DRE_VALIDADO:
                obj.codae_nega(user=request.user, justificativa=justificativa)
            else:
                obj.codae_nega_questionamento(
                    user=request.user, justificativa=justificativa
                )
            serializer = self.get_serializer(obj)
            return Response(serializer.data)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        permission_classes=(UsuarioCODAEGestaoAlimentacao,),
        methods=["patch"],
        url_path=constants.CODAE_AUTORIZA_PEDIDO,
    )
    def codae_autoriza_pedido(self, request, uuid=None):
        obj = self.get_object()
        justificativa = request.data.get("justificativa", "")
        try:
            if obj.status == obj.workflow_class.DRE_VALIDADO:
                obj.codae_autoriza(user=request.user, justificativa=justificativa)
            else:
                obj.codae_autoriza_questionamento(
                    user=request.user, justificativa=justificativa
                )
            serializer = self.get_serializer(obj)
            return Response(serializer.data)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=status.HTTP_400_BAD_REQUEST,
            )


class CodaeQuestionaTerceirizadaResponde:
    @action(
        detail=True,
        permission_classes=(UsuarioCODAEGestaoAlimentacao,),
        methods=["patch"],
        url_path=constants.CODAE_QUESTIONA_PEDIDO,
    )
    def codae_questiona_pedido(self, request, uuid=None):
        obj = self.get_object()
        observacao_questionamento_codae = request.data.get(
            "observacao_questionamento_codae", ""
        )
        try:
            obj.codae_questiona(
                user=request.user, justificativa=observacao_questionamento_codae
            )
            serializer = self.get_serializer(obj)
            return Response(serializer.data)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        permission_classes=(UsuarioEmpresaGenerico,),
        methods=["patch"],
        url_path=constants.TERCEIRIZADA_RESPONDE_QUESTIONAMENTO,
    )
    def terceirizada_responde_questionamento(self, request, uuid=None):
        obj = self.get_object()
        justificativa = request.data.get("justificativa", "")
        resposta_sim_nao = request.data.get("resposta_sim_nao", False)
        try:
            obj.terceirizada_responde_questionamento(
                user=request.user,
                justificativa=justificativa,
                resposta_sim_nao=resposta_sim_nao,
            )
            serializer = self.get_serializer(obj)
            return Response(serializer.data)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=status.HTTP_400_BAD_REQUEST,
            )


class TerceirizadaTomaCiencia:
    @action(
        detail=True,
        permission_classes=(UsuarioEmpresaGenerico,),
        methods=["patch"],
        url_path=constants.TERCEIRIZADA_TOMOU_CIENCIA,
    )
    def terceirizada_toma_ciencia(self, request, uuid=None):
        obj = self.get_object()
        try:
            obj.terceirizada_toma_ciencia(
                user=request.user,
            )
            serializer = self.get_serializer(obj)
            return Response(serializer.data)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=True,
        methods=["patch"],
        url_path=constants.MARCAR_CONFERIDA,
        permission_classes=(IsAuthenticated,),
    )
    def terceirizada_marca_como_conferida(self, request, uuid=None):
        solicitacao = self.get_object()
        solicitacao.terceirizada_conferiu_gestao = True
        solicitacao.save()
        serializer = self.get_serializer(solicitacao)
        return Response(serializer.data)


class InclusaoAlimentacaoViewSetBase(
    DataSolicitacaoContextMixin,
    EscolaIniciaCancela,
    DREValida,
    CodaeAutoriza,
    CodaeQuestionaTerceirizadaResponde,
    TerceirizadaTomaCiencia,
    ModelViewSet,
):
    lookup_field = "uuid"
    permission_classes = (IsAuthenticated,)
    funcao_relatorio = relatorio_inclusao_alimentacao_cei

    def get_permissions(self):
        if self.action in ["list"]:
            self.permission_classes = (IsAdminUser,)
        elif self.action in ["retrieve", "update"]:
            self.permission_classes = (IsAuthenticated, PermissaoParaRecuperarObjeto)
        elif self.action in ["create", "destroy"]:
            self.permission_classes = (IsAuthenticated, UsuarioEscolaTercTotal)
        return super(InclusaoAlimentacaoViewSetBase, self).get_permissions()

    def destroy(self, request, *args, **kwargs):
        solicitacao = self.get_object()
        if solicitacao.pode_excluir:
            return super().destroy(request, *args, **kwargs)
        else:
            return Response(
                dict(
                    detail=constants.StringsValidationErrors.EXCLUSAO_SOMENTE_RASCUNHO.value
                ),
                status=status.HTTP_403_FORBIDDEN,
            )


class InclusaoAlimentacaoDaCEIViewSet(InclusaoAlimentacaoViewSetBase):
    queryset = InclusaoAlimentacaoDaCEI.objects.all()
    serializer_class = serializers.InclusaoAlimentacaoDaCEISerializer
    permission_classes = (IsAuthenticated,)

    def get_serializer_class(self):
        if self.action in ["create", "update", "partial_update"]:
            return serializers_create.InclusaoAlimentacaoDaCEICreateSerializer
        return serializers.InclusaoAlimentacaoDaCEISerializer

    @action(
        detail=False,
        url_path=constants.SOLICITACOES_DO_USUARIO,
        permission_classes=(UsuarioEscolaTercTotal,),
    )
    def minhas_solicitacoes(self, request):
        usuario = request.user
        alimentacoes_normais = InclusaoAlimentacaoDaCEI.get_solicitacoes_rascunho(
            usuario
        )
        page = self.paginate_queryset(alimentacoes_normais)
        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)

    @action(
        detail=True,
        methods=["GET"],
        url_path=f"{constants.RELATORIO}",
        permission_classes=(IsAuthenticated,),
    )
    def relatorio(self, request, uuid=None):
        return relatorio_inclusao_alimentacao_cei(solicitacao=self.get_object())


class MotivoInclusaoContinuaViewSet(ReadOnlyModelViewSet):
    lookup_field = "uuid"
    queryset = MotivoInclusaoContinua.objects.all()
    serializer_class = serializers.MotivoInclusaoContinuaSerializer


class MotivoInclusaoNormalViewSet(ReadOnlyModelViewSet):
    lookup_field = "uuid"
    queryset = MotivoInclusaoNormal.objects.all()
    serializer_class = serializers.MotivoInclusaoNormalSerializer


class GrupoInclusaoAlimentacaoNormalViewSet(InclusaoAlimentacaoViewSetBase):
    queryset = GrupoInclusaoAlimentacaoNormal.objects.all()
    serializer_class = serializers.GrupoInclusaoAlimentacaoNormalSerializer
    permission_classes = (IsAuthenticated,)

    def get_serializer_class(self):
        if self.action in ["create", "update", "partial_update"]:
            return serializers_create.GrupoInclusaoAlimentacaoNormalCreationSerializer
        return serializers.GrupoInclusaoAlimentacaoNormalSerializer

    def get_permissions(self):
        if self.action in ["list"]:
            self.permission_classes = (IsAdminUser,)
        elif self.action in ["retrieve", "update"]:
            self.permission_classes = (IsAuthenticated, PermissaoParaRecuperarObjeto)
        elif self.action in ["create", "destroy"]:
            self.permission_classes = (UsuarioEscolaTercTotal,)
        return super(GrupoInclusaoAlimentacaoNormalViewSet, self).get_permissions()

    @action(
        detail=False,
        url_path=constants.SOLICITACOES_DO_USUARIO,
        permission_classes=(UsuarioEscolaTercTotal,),
    )
    def minhas_solicitacoes(self, request):
        usuario = request.user
        alimentacoes_normais = GrupoInclusaoAlimentacaoNormal.get_solicitacoes_rascunho(
            usuario
        )
        page = self.paginate_queryset(alimentacoes_normais)
        serializer = serializers.GrupoInclusaoAlimentacaoNormalSerializer(
            page, many=True
        )
        return self.get_paginated_response(serializer.data)

    @action(
        detail=True,
        methods=["GET"],
        url_path=f"{constants.RELATORIO}",
        permission_classes=(IsAuthenticated,),
    )
    def relatorio(self, request, uuid=None):
        # TODO: essa função parece ser bem genérica, talvez possa ser incluida
        # por composição
        return relatorio_inclusao_alimentacao_normal(
            request, solicitacao=self.get_object()
        )


class InclusaoAlimentacaoContinuaViewSet(
    DataSolicitacaoContextMixin,
    DREValida,
    CodaeAutoriza,
    CodaeQuestionaTerceirizadaResponde,
    TerceirizadaTomaCiencia,
    ModelViewSet,
):
    lookup_field = "uuid"
    queryset = InclusaoAlimentacaoContinua.objects.all()
    permission_classes = (IsAuthenticated,)
    serializer_class = serializers.InclusaoAlimentacaoContinuaSerializer
    funcao_relatorio = relatorio_inclusao_alimentacao_continua

    def get_serializer_class(self):
        if self.action in ["create", "update", "partial_update"]:
            return serializers_create.InclusaoAlimentacaoContinuaCreationSerializer
        return serializers.InclusaoAlimentacaoContinuaSerializer

    def get_permissions(self):
        if self.action in ["list"]:
            self.permission_classes = (IsAdminUser,)
        elif self.action in ["retrieve", "update"]:
            self.permission_classes = (IsAuthenticated, PermissaoParaRecuperarObjeto)
        elif self.action in ["create", "destroy"]:
            self.permission_classes = (UsuarioEscolaTercTotal,)
        return super(InclusaoAlimentacaoContinuaViewSet, self).get_permissions()

    @action(
        detail=True,
        permission_classes=(UsuarioEscolaTercTotal,),
        methods=["patch"],
        url_path=constants.ESCOLA_INICIO_PEDIDO,
    )
    def inicio_de_pedido(self, request, uuid=None):
        obj = self.get_object()
        try:
            obj.inicia_fluxo(
                user=request.user,
            )
            serializer = self.get_serializer(obj)
            return Response(serializer.data)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=status.HTTP_400_BAD_REQUEST,
            )

    def _encerrar_periodos_inclusao_continua(
        self, obj, uuids_selecionados, encerrado_a_partir_de_str, justificativa, user
    ):
        """Encerra períodos de inclusão contínua evitando duplicidade de log."""
        if obj.status == obj.workflow_class.ESCOLA_CANCELOU:
            raise InvalidTransitionError(MSG_SOLICITACAO_JA_CANCELADA)
        encerrado_a_partir_de = datetime.datetime.strptime(
            encerrado_a_partir_de_str, FORMATO_DATA_BRASILEIRO
        ).date()
        atualizados = obj.quantidades_periodo.filter(
            uuid__in=uuids_selecionados,
            encerrado_a_partir_de__isnull=True,
            cancelado=False,
        ).update(
            encerrado_a_partir_de=encerrado_a_partir_de,
            cancelado_justificativa=justificativa,
        )
        if atualizados == 0:
            raise InvalidTransitionError(
                "Período(s) selecionado(s) já foram encerrados ou cancelados."
            )
        obj.salvar_log_transicao(
            status_evento=LogSolicitacoesUsuario.ESCOLA_ALTEROU_ENCERRAMENTO_INCLUSAO_CONTINUA,
            usuario=user,
            justificativa=justificativa,
        )
        services.enviar_email_ue_cancelar_pedido_parcialmente(obj)
        remove_medicao_programas_e_projetos_se_inclusao_inativa(
            obj, encerrado_a_partir_de
        )

    def _cancelar_periodos_inclusao_continua(
        self, obj, uuids_selecionados, justificativa, user
    ):
        """Cancela total ou parcialmente períodos de inclusão contínua sem duplicidade."""
        if obj.status == obj.workflow_class.ESCOLA_CANCELOU:
            raise InvalidTransitionError(MSG_SOLICITACAO_JA_CANCELADA)
        total = obj.quantidades_periodo.count()
        cancelados = obj.quantidades_periodo.filter(cancelado=True).count()
        novos = obj.quantidades_periodo.filter(
            uuid__in=uuids_selecionados, cancelado=False
        ).count()
        if uuids_selecionados and novos == 0:
            raise InvalidTransitionError(
                "Período(s) selecionado(s) já foram cancelados."
            )
        if cancelados + novos == total:
            obj.cancelar_pedido(user=user, justificativa=justificativa)
        elif novos > 0:
            services.enviar_email_ue_cancelar_pedido_parcialmente(obj)
        obj.quantidades_periodo.filter(
            uuid__in=uuids_selecionados, cancelado=False
        ).update(cancelado=True, cancelado_justificativa=justificativa)

    @action(
        detail=True,
        permission_classes=(UsuarioEscolaTercTotal,),
        methods=["patch"],
        url_path=constants.ESCOLA_CANCELA,
    )
    def escola_cancela_pedido(self, request, uuid=None):
        obj = self.get_object()
        quantidades_periodo = request.data.get("quantidades_periodo", [])
        justificativa = request.data.get("justificativa", "")
        encerrado_a_partir_de_str = request.data.get("encerrado_a_partir_de", None)
        try:
            with transaction.atomic():
                obj = self.get_queryset().select_for_update(of=("self",)).get(pk=obj.pk)
                uuids_selecionados = [
                    qtd_periodo["uuid"]
                    for qtd_periodo in quantidades_periodo
                    if qtd_periodo["cancelado"]
                ]
                if encerrado_a_partir_de_str:
                    self._encerrar_periodos_inclusao_continua(
                        obj,
                        uuids_selecionados,
                        encerrado_a_partir_de_str,
                        justificativa,
                        request.user,
                    )
                else:
                    self._cancelar_periodos_inclusao_continua(
                        obj, uuids_selecionados, justificativa, request.user
                    )
                serializer = self.get_serializer(obj)
                return Response(serializer.data)
        except InvalidTransitionError as e:
            return Response(
                dict(detail=f"Erro de transição de estado: {e}"),
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(
        detail=False,
        url_path=constants.SOLICITACOES_DO_USUARIO,
        permission_classes=(UsuarioEscolaTercTotal,),
    )
    def minhas_solicitacoes(self, request):
        usuario = request.user
        inclusoes_continuas = InclusaoAlimentacaoContinua.get_solicitacoes_rascunho(
            usuario
        )
        page = self.paginate_queryset(inclusoes_continuas)
        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)

    @action(
        detail=True,
        methods=["GET"],
        url_path=f"{constants.RELATORIO}",
        permission_classes=(IsAuthenticated,),
    )
    def relatorio(self, request, uuid=None):
        return relatorio_inclusao_alimentacao_continua(solicitacao=self.get_object())

    def destroy(self, request, *args, **kwargs):
        grupo_alimentacao_normal = self.get_object()
        if grupo_alimentacao_normal.pode_excluir:
            return super().destroy(request, *args, **kwargs)
        else:
            return Response(
                dict(
                    detail=constants.StringsValidationErrors.EXCLUSAO_SOMENTE_RASCUNHO.value
                ),
                status=status.HTTP_403_FORBIDDEN,
            )


class InclusaoAlimentacaoCEMEIViewSet(
    ModelViewSet,
    EscolaIniciaCancela,
    DREValida,
    CodaeAutoriza,
    CodaeQuestionaTerceirizadaResponde,
    TerceirizadaTomaCiencia,
):
    lookup_field = "uuid"
    queryset = InclusaoDeAlimentacaoCEMEI.objects.all()
    permission_classes = (IsAuthenticated,)

    def get_serializer_class(self):
        if self.action in ["create", "update", "partial_update"]:
            return serializers_create.InclusaoDeAlimentacaoCEMEICreateSerializer
        elif self.action == "retrieve":
            return serializers.InclusaoDeAlimentacaoCEMEIRetrieveSerializer
        return serializers.InclusaoDeAlimentacaoCEMEISerializer

    def get_permissions(self):
        if self.action in ["list"]:
            self.permission_classes = (IsAuthenticated,)
        elif self.action in ["retrieve", "update", "destroy"]:
            self.permission_classes = (IsAuthenticated, PermissaoParaRecuperarObjeto)
        elif self.action in ["create"]:
            self.permission_classes = (UsuarioEscolaTercTotal,)
        return super(InclusaoAlimentacaoCEMEIViewSet, self).get_permissions()

    def get_queryset(self):
        queryset = InclusaoDeAlimentacaoCEMEI.objects.all()
        user = self.request.user
        if user.tipo_usuario == "escola":
            queryset = queryset.filter(escola=user.vinculo_atual.instituicao)
        elif user.tipo_usuario == "diretoriaregional":
            queryset = queryset.filter(rastro_dre=user.vinculo_atual.instituicao)
        elif user.tipo_usuario == "terceirizada":
            queryset = queryset.filter(
                rastro_terceirizada=user.vinculo_atual.instituicao
            )
        if "status" in self.request.query_params:
            queryset = queryset.filter(
                status=self.request.query_params.get("status").upper()
            )
        return queryset

    def destroy(self, request, *args, **kwargs):
        inclusao_alimentacao_cemei = self.get_object()
        if inclusao_alimentacao_cemei.pode_excluir:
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
        methods=["GET"],
        url_path=f"{constants.RELATORIO}",
        permission_classes=(IsAuthenticated,),
    )
    def relatorio(self, request, uuid=None):
        return relatorio_inclusao_alimentacao_cemei(
            request, solicitacao=self.get_object()
        )
