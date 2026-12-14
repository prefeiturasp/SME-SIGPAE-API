import { When, Then } from 'cypress-cucumber-preprocessor/steps'

const uuidRegex = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const periodo = { mes: '11', ano: '2026' }
let escolaReferencia

function consultar(contexto, opcoes) {
	return cy.executar_log_quantidade_dietas(opcoes).then((response) => { contexto.response = response })
}

function filtrosBase() {
	return { escola_uuid: escolaReferencia.uuid, ...periodo }
}

function comPerfil(perfil, executar) {
	if (escolaReferencia) return autenticarLogsDietas(perfil).then(executar)
	// EMEF fornece apenas a referencia da escola. O GET final usa o perfil solicitado.
	return autenticarLogsDietas('EMEF').then(() => cy.consultar_referencia_log_dietas('usuarios/meus-dados/')).then((response) => {
		expect(response.status, 'escola de referencia').to.eq(200)
		const instituicao = response.body.vinculo_atual.instituicao
		expect(instituicao.uuid).to.match(uuidRegex)
		escolaReferencia = { uuid: instituicao.uuid }
	}).then(() => autenticarLogsDietas(perfil)).then(executar)
}

function validarLog(log) {
	expect(log).to.include.all.keys('escola', 'classificacao', 'dia', 'periodo_escolar', 'criado_em', 'data', 'quantidade', 'cei_ou_emei', 'infantil_ou_fundamental')
	expect(log.escola).to.eq(escolaReferencia.uuid)
	expect(log.classificacao).to.be.a('string').and.not.be.empty
	expect(log.quantidade).to.be.a('number').and.at.least(0)
	expect(Number.isInteger(log.quantidade)).to.eq(true)
	expect(log.data).to.match(/^\d{2}\/\d{2}\/\d{4}$/)
	expect(log.dia).to.match(/^\d{2}$/)
	expect(log.dia).to.eq(log.data.slice(0, 2))
	expect(log.data.slice(3, 5)).to.eq(periodo.mes)
	expect(log.data.slice(6)).to.eq(periodo.ano)
	if (log.periodo_escolar !== null) expect(log.periodo_escolar).to.match(uuidRegex)
}

When('consulto logs de quantidade de dietas autorizadas com perfil {string}', function (perfil) {
	return comPerfil(perfil, () => consultar(this, { qs: filtrosBase() }))
})

Then('logs de quantidade de dietas autorizadas retorna status {int}', function (status) {
	expect(this.response.status).to.eq(status)
	if ([401, 403, 405].includes(status)) expect(this.response.body.detail).to.be.a('string').and.not.be.empty
})

Then('os logs de dietas retornam uma lista valida sem paginacao', function () {
	expect(this.response.body).to.be.an('array').and.not.be.empty
	this.response.body.forEach(validarLog)
})

When('consulto logs de quantidade de dietas com acesso {string}', function (acesso) {
	cy.clearCookies()
	return consultar(this, {
		token: acesso === 'ausente' ? null : 'token-invalido',
		qs: { escola_uuid: '00000000-0000-0000-0000-000000000000', ...periodo },
	})
})

When('executo metodo {string} nao publicado nos logs de dietas com perfil {string}', function (method, perfil) {
	return comPerfil(perfil, () => consultar(this, {
		method, qs: filtrosBase(), body: ['POST', 'PUT', 'PATCH'].includes(method) ? {} : undefined,
	}))
})

When('filtro logs de dietas pelo campo {string} com valor {string} e perfil {string}', function (campo, valor, perfil) {
	this.campoFiltroDieta = campo
	return comPerfil(perfil, () => consultar(this, { qs: { ...filtrosBase(), [campo]: valor } }))
})

Then('os logs de dietas retornam lista vazia', function () {
	expect(this.response.body).to.deep.eq([])
})

Then('os logs de dietas informam erro no filtro UUID', function () {
	expect(this.response.body[this.campoFiltroDieta]).to.be.an('array').and.not.be.empty
})

When('filtro logs de dietas por {string} usando dados existentes com perfil {string}', function (filtro, perfil) {
	return comPerfil(perfil, () => cy.executar_log_quantidade_dietas({ qs: filtrosBase() })).then((response) => {
		expect(response.status).to.eq(200)
		expect(response.body, 'logs da escola em 11/2026').to.be.an('array').and.not.be.empty
		const referencia = response.body.find((log) => log.periodo_escolar !== null)
		expect(referencia, 'registro com periodo escolar para os filtros').to.exist
		this.referenciaDieta = referencia
		this.filtroDieta = filtro
		const qs = filtrosBase()
		if (['periodo', 'combinado'].includes(filtro)) qs.periodo_escolar = referencia.periodo_escolar
		if (['segmento', 'combinado'].includes(filtro)) qs.cei_ou_emei = referencia.cei_ou_emei
		if (['classificacao', 'combinado'].includes(filtro)) {
			return cy.consultar_referencia_log_dietas('classificacoes-dieta/').then((classificacoes) => {
				expect(classificacoes.status).to.eq(200)
				const lista = Array.isArray(classificacoes.body) ? classificacoes.body : classificacoes.body.results
				const item = lista.find((tipo) => tipo.nome === referencia.classificacao)
				expect(item, 'ID da classificacao de dieta').to.exist
				qs.classificacao = item.id
				return consultar(this, { qs })
			})
		}
		if (filtro === 'nome_periodo') {
			return cy.consultar_referencia_log_dietas('periodos-escolares/' + referencia.periodo_escolar + '/').then((periodoEscolar) => {
				expect(periodoEscolar.status).to.eq(200)
				qs.nome_periodo_escolar = periodoEscolar.body.nome
				return consultar(this, { qs })
			})
		}
		return consultar(this, { qs })
	})
})

Then('os logs de dietas respeitam os filtros selecionados', function () {
	expect(this.response.body).to.be.an('array').and.not.be.empty
	this.response.body.forEach((log) => {
		validarLog(log)
		if (['periodo', 'nome_periodo', 'combinado'].includes(this.filtroDieta)) expect(log.periodo_escolar).to.eq(this.referenciaDieta.periodo_escolar)
		if (['classificacao', 'combinado'].includes(this.filtroDieta)) expect(log.classificacao).to.eq(this.referenciaDieta.classificacao)
		if (['segmento', 'combinado'].includes(this.filtroDieta)) expect(log.cei_ou_emei).to.eq(this.referenciaDieta.cei_ou_emei)
	})
})

When('consulto logs de dietas com unificado {string} e perfil {string}', function (unificado, perfil) {
	this.unificadoDieta = unificado === 'true'
	return comPerfil(perfil, () => consultar(this, { qs: { ...filtrosBase(), unificado } }))
})

Then('os logs de dietas respeitam o filtro de unificado', function () {
	expect(this.response.body).to.be.an('array').and.not.be.empty
	this.response.body.forEach((log) => {
		validarLog(log)
		expect(log.periodo_escolar === null).to.eq(this.unificadoDieta)
	})
})

function autenticarLogsDietas(perfil) {
	const usuarios = {
		COORDENADOR_LOGISTICA: 'usuario_coordenador_logistica',
		COORDENADOR_CODAE_DILOG_LOGISTICA: 'usuario_coordenador_codae_dilog_logistica',
		COORDENADOR_SUPERVISAO_NUTRICAO: 'usuario_coordenador_supervisao_nutricao',
		DILOG_CRONOGRAMA: 'usuario_dilog_cronograma', DILOG_QUALIDADE: 'usuario_dilog_qualidade',
		ABASTECIMENTO: 'usuario_abastecimento', DIRETOR_UE: 'usuario_diretor_ue',
		CODAE: 'usuario_codae', GPCODAE: 'usuario_gpcodae', DRE: 'usuario_dre',
		CLASSIFICACOES_DIETA: 'usuario_classificacoes_dieta', USUARIO_ESCOLA_CEI_ADMIN: 'usuario_escola_cei_admin',
		MEDICAO: 'usuario_medicao', DISTRIBUIDOR: 'usuario_distribuidor',
		EMEF: 'usuario_emef', CEMEI: 'usuario_cemei', CEI: 'usuario_cei', CCI: 'usuario_cci',
		DILOG_DIRETORIA: 'usuario_dilog_diretoria', ADMINISTRADOR_EMPRESA: 'usuario_administrador_empresa',
	}
	expect(Object.hasOwn(usuarios, perfil), 'perfil ' + perfil + ' esta mapeado').to.eq(true)
	const usuario = Cypress.env(usuarios[perfil])
	expect(typeof usuario === 'string' && usuario.length > 0, 'credencial de ' + perfil).to.eq(true)
	return cy.autenticar_login(usuario, Cypress.env('senha'))
}
