/// <reference types='cypress' />

Cypress.Commands.add('executar_log_dietas_recreio', ({ method = 'GET', token = globalThis.token, qs, body } = {}) => {
	return cy.request({
		method, url: Cypress.config('baseUrl') + 'api/log-quantidade-dietas-autorizadas-recreio-nas-ferias/',
		qs, body, headers: token ? { Authorization: 'JWT ' + token } : {},
		failOnStatusCode: false, timeout: 60000, log: false,
	})
})

