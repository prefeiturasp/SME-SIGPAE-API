import postgreSQL from 'cypress-postgresql'
postgreSQL.loadDBCommands()

import './commands_api/commands_login'
import './step_definitions/api_login'

import './commands_api/commands_api_token_auth'
import './step_definitions/api_token_auth'

import './commands_api/commands_api_version'
import './step_definitions/api_version'

import './commands_api/commands_analise_sensorial'
import './step_definitions/analise_sensorial'

import './commands_api/commands_alimentos'
import './step_definitions/alimentos'

import './commands_api/commands_alergias_intolerancias'
import './step_definitions/alergias_intolerancias'

import './commands_api/commands_alimentos_da_guia'
import './step_definitions/alimentos_da_guia'

import './commands_api/commands_alteracoes_cardapio'
import './step_definitions/alteracoes_cardapio'

import './commands_api/commands_alteracoes_cardapio_cemei'
import './step_definitions/alteracoes_cardapio_cemei'

import './commands_api/commands_alunos'
import './step_definitions/alunos'

import './commands_api/commands_cadastro'
import './step_definitions/cadastro'

import './commands_api/commands_cadastro_produtos_edital'
import './step_definitions/cadastro_produtos_edital'

import './commands_api/commands_classificacoes_dieta'
import './step_definitions/classificacoes_dieta'

import './commands_api/commands_classificacoes_dieta_id'
import './step_definitions/classificacoes_dieta_id'

import './commands_api/commands_calendario_cronogramas'
import './step_definitions/calendario_cronogramas'

import './commands_api/commands_conferencia_da_guia'
import './step_definitions/conferencia_da_guia'

import './commands_api/commands_conferencia_da_guia_com_ocorrencia'
import './step_definitions/conferencia_da_guia_com_ocorrencia'

import './commands_api/commands_conferencia_individual'
import './step_definitions/conferencia_individual'

import './commands_api/commands_codae'
import './step_definitions/codae'

import './commands_api/commands_contratos'
import './step_definitions/contratos'

import './commands_api/commands_dashboard_produtos'
import './step_definitions/dashboard_produtos'

import './commands_api/commands_dados_alunos_eol'
import './step_definitions/dados_alunos_eol'

import './commands_api/commands_dias_letivos'
import './step_definitions/dias_letivos'

import './commands_api/commands_dias_uteis'
import './step_definitions/dias_uteis'

import './commands_api/commands_documentos_de_recebimento'
import './step_definitions/documentos_de_recebimento'

import './commands_api/commands_codae_solicitacoes'
import './step_definitions/codae_solicitacoes'

import './commands_api/commands_cronogramas'
import './step_definitions/cronogramas'

import './commands_api/commands_dre_solicitacoes'
import './step_definitions/dre_solicitacoes'

import './commands_api/commands_dre'
import './step_definitions/dre'

import './commands_api/commands_dre_simplissima'
import './step_definitions/dre_simplissima'

import './commands_api/commands_editais'
import './step_definitions/editais'

import './commands_api/commands_editais_contratos'
import './step_definitions/editais_contratos'

import './commands_api/commands_embalagens_produto'
import './step_definitions/embalagens_produto'

import './commands_api/commands_emails_terceirizadas_modulos'
import './step_definitions/emails_terceirizadas_modulos'

import './commands_api/commands_escola_solicitacoes'
import './step_definitions/escola_solicitacoes'

import './commands_api/commands_escola_simplissima'
import './step_definitions/escola_simplissima'

import './commands_api/commands_escolas_simplissima_com_dre'
import './step_definitions/escolas_simplissima_com_dre'

import './commands_api/commands_escolas_simplissima_com_dre_unpaginated'
import './step_definitions/escolas_simplissima_com_dre_unpaginated'

import './commands_api/commands_escolas_simplissima_com_eol'
import './step_definitions/escolas_simplissima_com_eol'

import './commands_api/commands_fabricantes'
import './step_definitions/fabricantes'

import './commands_api/commands_faixas_etarias'
import './step_definitions/faixa_etarias'

import './commands_api/commands_feriados_ano'
import './step_definitions/feriados_ano'

import './commands_api/commands_imr'
import './step_definitions/imr'

import './commands_api/commands_informacoes_nutricionais'
import './step_definitions/informacoes_nutricionais'

import './commands_api/commands_itens_cadastros'
import './step_definitions/itens_cadastros'

import './commands_api/commands_laboratorios'
import './step_definitions/laboratorios'

import './commands_api/commands_marcas'
import './step_definitions/marcas'

import './commands_api/commands_modalidades'
import './step_definitions/modalidades'

import './commands_api/commands_motivo_alteracao_ue'
import './step_definitions/motivo_alteracao_ue'

import './commands_api/commands_motivos_alteracao_cardapio'

import './commands_api/commands_motivos_dre_nao_valida'
import './step_definitions/motivos_dre_nao_valida'

import './commands_api/commands_motivos_negacao'
import './step_definitions/motivos_negacao'

import './commands_api/commands_motivos_inclusao_normal'

import './commands_api/commands_motivos_suspensao_cardapio'

import './commands_api/commands_nome_de_produtos_edital'
import './step_definitions/nome_de_produtos_edital'

import './commands_api/commands_perfis'
import './step_definitions/perfis'

import './commands_api/commands_perfis_vinculados'
import './step_definitions/perfis_vinculados'

import './commands_api/commands_periodos_escolares'
import './step_definitions/periodos_escolares'

import './commands_api/commands_terceirizadas'
import './step_definitions/terceirizadas'

import './commands_api/commands_ajuste_saldo_laudo'
import './step_definitions/ajuste_saldo_laudo'

import './commands_api/commands_alteracoes_cardapio_cei'
import './step_definitions/alteracoes_cardapio_cei'

import './commands_api/commands_cadastro_com_coresso'
import './step_definitions/cadastro_com_coresso'

import './commands_api/commands_categorias_pergunta_frequente'
import './step_definitions/categorias_pergunta_frequente'

import './commands_api/commands_confirmar_email'
import './step_definitions/confirmar_email'

import './commands_api/commands_cronogramas_semanais'
import './step_definitions/cronogramas_semanais'

import './commands_api/commands_dados_usuario_eol_completo'
import './step_definitions/dados_usuario_eol_completo'

import './commands_api/commands_dias_calendario'
import './step_definitions/dias_calendario'

import './commands_api/commands_dias_semana'
import './step_definitions/dias_semana'

import './commands_api/commands_dias_suspensao_atividades'
import './step_definitions/dias_suspensao_atividades'

import './commands_api/commands_downloads'
import './step_definitions/downloads'

import './commands_api/commands_empresas_nao_terceirizadas'
import './step_definitions/empresas_nao_terceirizadas'

import './commands_api/commands_escola_quantidade_alunos_por_periodo_e_faixa_etaria'
import './step_definitions/escola_quantidade_alunos_por_periodo_e_faixa_etaria'

import './commands_api/commands_escolas_para_filtros'
import './step_definitions/escolas_para_filtros'

import './commands_api/commands_escolas_simples'
import './step_definitions/escolas_simples'

import './commands_api/commands_ficha_tecnica'
import './step_definitions/ficha_tecnica'

import './commands_api/commands_fichas_de_recebimento'
import './step_definitions/fichas_de_recebimento'

import './commands_api/commands_grupos_inclusao_alimentacao_normal'
import './step_definitions/grupos_inclusao_alimentacao_normal'

import './commands_api/commands_grupos_suspensoes_alimentacao'
import './step_definitions/grupos_suspensoes_alimentacao'

import './commands_api/commands_grupos_unidade_escolar'
import './step_definitions/grupos_unidade_escolar'

import './commands_api/commands_guias_da_requisicao'
import './step_definitions/guias_da_requisicao'

import './commands_api/commands_historico_escola'
import './step_definitions/historico_escola'

import './commands_api/commands_homologacoes_produtos'
import './step_definitions/homologacoes_produtos'

import './commands_api/commands_horario_combo_unidade_escolar'
import './step_definitions/horario_combo_unidade_escolar'

import './commands_api/commands_inclusao_alimentacao_cemei'
import './step_definitions/inclusao_alimentacao_cemei'

import './commands_api/commands_inclusao_alimentacao'
import './step_definitions/inclusao_alimentacao'

import './commands_api/commands_inclusoes_alimentacao_continua'
import './step_definitions/inclusoes_alimentacao_continua'

import './commands_api/commands_inclusoes_alimentacao_da_cei'
import './step_definitions/inclusoes_alimentacao_da_cei'

import './commands_api/commands_insucesso_de_entrega'
import './step_definitions/insucesso_de_entrega'

import './commands_api/commands_interrupcao_programada_entrega'
import './step_definitions/interrupcao_programada_entrega'

import './commands_api/commands_inversoes_dia_cardapio'
import './step_definitions/inversoes_dia_cardapio'

import './commands_api/commands_kit_lanches'
import './step_definitions/kit_lanches'

import './commands_api/commands_lancamento_diario'
import './step_definitions/lancamento_diario'

import './commands_api/commands_layouts_de_embalagem'
import './step_definitions/layouts_de_embalagem'

import './commands_api/commands_log_alunos_matriculados_faixa_etaria_dia'
import './step_definitions/log_alunos_matriculados_faixa_etaria_dia'

import './commands_api/commands_log_quantidade_dietas_autorizadas'
import './step_definitions/log_quantidade_dietas_autorizadas'

import './commands_api/commands_log_quantidade_dietas_autorizadas_cei'
import './step_definitions/log_quantidade_dietas_autorizadas_cei'

<<<<<<< HEAD
import './commands_api/commands_log_quantidade_dietas_autorizadas_recreio_nas_ferias_cei'
import './step_definitions/log_quantidade_dietas_autorizadas_recreio_nas_ferias_cei'

import './commands_api/commands_log_quantidade_dietas_autorizadas_recreio_nas_ferias'
import './step_definitions/log_quantidade_dietas_autorizadas_recreio_nas_ferias'

import './commands_ui/commands_login'
import './step_definitions/login'

import './commands_ui/commands_globais'

import './step_definitions/cadastro_empresas'

import './step_definitions/catalogos'

import '@shelex/cypress-allure-plugin'
import 'cypress-cloud/support'

Cypress.on('uncaught:exception', (err, runnable) => {
	if (err.message.includes('zygote_host_impl_linux')) {
		return false
	}
})
=======
import './commands_api/commands_lotes'
import './step_definitions/lotes'
<<<<<<< HEAD
>>>>>>> sigpae/lotes
=======

import './commands_api/commands_lotes_simples'
import './step_definitions/lotes_simples'
>>>>>>> sigpae/lotes-simples
