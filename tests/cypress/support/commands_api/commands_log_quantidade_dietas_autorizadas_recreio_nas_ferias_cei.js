/// <reference types='cypress' />

Cypress.Commands.add('executar_log_dietas_recreio_cei', ({ method = 'GET', token = globalThis.token, qs, body } = {}) => {
	return cy.request({
		method, url: Cypress.config('baseUrl') + 'api/log-quantidade-dietas-autorizadas-recreio-nas-ferias-cei/',
		qs, body, headers: token ? { Authorization: 'JWT ' + token } : {},
		failOnStatusCode: false, timeout: 60000, log: false,
	})
})

Cypress.Commands.add('consultar_referencia_dietas_recreio_cei', (recurso) => {
	return cy.request({
		method: 'GET', url: Cypress.config('baseUrl') + 'api/' + recurso,
		headers: { Authorization: 'JWT ' + globalThis.token },
		failOnStatusCode: false, timeout: 60000, log: false,
	})
})
