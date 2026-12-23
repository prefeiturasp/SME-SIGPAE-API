"""Rotas da API do módulo de recebimento."""

from django.urls import include, path
from rest_framework import routers

from .ajuste_saldo_laudo.api.viewsets import AjusteSaldoModelViewSet
from .api import viewsets
from .documento_pagamento.api.viewsets import DocumentoDePagamentoModelViewSet

router = routers.DefaultRouter()

router.register(
    "questoes-conferencia",
    viewsets.QuestoesConferenciaModelViewSet,
)
router.register(
    "questoes-por-produto",
    viewsets.QuestoesPorProdutoModelViewSet,
)
router.register(
    "rascunho-ficha-de-recebimento",
    viewsets.FichaDeRecebimentoRascunhoViewSet,
    basename="rascunho-ficha-de-recebimento",
)
router.register(
    "fichas-de-recebimento",
    viewsets.FichaRecebimentoModelViewSet,
    basename="fichas-de-recebimento",
)
router.register(
    "reposicao-ficha-de-recebimento",
    viewsets.FichaDeRecebimentoReposicaoViewSet,
    basename="reposicao-ficha-de-recebimento",
)
router.register(
    "reposicao-cronograma-ficha-recebimento",
    viewsets.ReposicaoCronogramaFichaRecebimentoViewSet,
    basename="reposicao-cronograma-ficha-recebimento",
)
router.register(
    "ajuste-saldo-laudo",
    AjusteSaldoModelViewSet,
    basename="ajuste-saldo-laudo",
)
router.register(
    "documentos-de-pagamento",
    DocumentoDePagamentoModelViewSet,
    basename="documentos-de-pagamento",
)


urlpatterns = [path("", include(router.urls))]
