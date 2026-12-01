import { When, Then } from 'cypress-cucumber-preprocessor/steps'

const uuidRegex = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const periodo = { mes: '01', ano: '2026' }
let escolaReferencia

function consultar(contexto, opcoes) {
	return cy.executar_log_dietas_recreio_cei(opcoes).then((response) => { contexto.response = response })
}

function filtrosBase() {
	return { escola_uuid: escolaReferencia.uuid, ...periodo }
}

function comPerfil(perfil, executar) {
	if (escolaReferencia) return autenticarLogsDietas(perfil).then(executar)
	// CEI fornece apenas a referencia da escola. O GET final usa o perfil solicitado.
	return autenticarLogsDietas('CEI').then(() => cy.consultar_referencia_dietas_recreio_cei('usuarios/meus-dados/')).then((response) => {
		expect(response.status, 'escola de referencia').to.eq(200)
		const instituicao = response.body.vinculo_atual.instituicao
		expect(instituicao.uuid).to.match(uuidRegex)
		escolaReferencia = { uuid: instituicao.uuid, nome: instituicao.nome }
	}).then(() => autenticarLogsDietas(perfil)).then(executar)
}

function validarLog(log) {
	expect(log).to.include.all.keys('escola', 'classificacao', 'dia', 'criado_em', 'data', 'quantidade', 'faixa_etaria')
	expect(log.escola).to.eq(escolaReferencia.nome)
	expect(log.faixa_etaria.uuid).to.match(uuidRegex)
	expect(log.faixa_etaria.inicio).to.be.a('number')
	expect(log.faixa_etaria.fim).to.be.a('number')
	expect(log.classificacao).to.be.a('string').and.not.be.empty
	expect(log.quantidade).to.be.a('number').and.at.least(0)
	expect(Number.isInteger(log.quantidade)).to.eq(true)
	expect(log.data).to.match(/^\d{2}\/\d{2}\/\d{4}$/)
	expect(log.dia).to.match(/^\d{2}$/)
	expect(log.dia).to.eq(log.data.slice(0, 2))
	expect(log.data.slice(3, 5)).to.eq(periodo.mes)
	expect(log.data.slice(6)).to.eq(periodo.ano)
}

When('consulto logs CEI de quantidade de dietas no Recreio nas Ferias autorizadas com perfil {string}', function (perfil) {
	return comPerfil(perfil, () => consultar(this, { qs: filtrosBase() }))
})

Then('logs CEI de quantidade de dietas no Recreio nas Ferias autorizadas retorna status {int}', function (status) {
	expect(this.response.status).to.eq(status)
	if ([401, 403, 405].includes(status)) expect(this.response.body.detail).to.be.a('string').and.not.be.empty
})

Then('os logs CEI de dietas no Recreio nas Ferias retornam uma lista valida sem paginacao', function () {
	expect(this.response.body).to.be.an('array').and.not.be.empty
	this.response.body.forEach(validarLog)
})

When('consulto logs CEI de quantidade de dietas no Recreio nas Ferias com acesso {string}', function (acesso) {
	cy.clearCookies()
	return consultar(this, {
		token: acesso === 'ausente' ? null : 'token-invalido',
		qs: { escola_uuid: '00000000-0000-0000-0000-000000000000', ...periodo },
	})
})

When('executo metodo {string} nao publicado nos logs CEI de dietas no Recreio nas Ferias com perfil {string}', function (method, perfil) {
	return comPerfil(perfil, () => consultar(this, {
		method, qs: filtrosBase(), body: ['POST', 'PUT', 'PATCH'].includes(method) ? {} : undefined,
	}))
})

When('filtro logs CEI de dietas no Recreio nas Ferias pelo campo {string} com valor {string} e perfil {string}', function (campo, valor, perfil) {
	this.campoFiltroDieta = campo
	return comPerfil(perfil, () => consultar(this, { qs: { ...filtrosBase(), [campo]: valor } }))
})

Then('os logs CEI de dietas no Recreio nas Ferias retornam lista vazia', function () {
	expect(this.response.body).to.deep.eq([])
})

Then('os logs CEI de dietas no Recreio nas Ferias informam erro no filtro UUID', function () {
	expect(this.response.body[this.campoFiltroDieta]).to.be.an('array').and.not.be.empty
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
	expect(typeof usuario === 'string' && usuario.length > 0, 'credencial de ' + perfil + ' configurada').to.eq(true)
	return cy.autenticar_login(usuario, Cypress.env('senha'))
}
