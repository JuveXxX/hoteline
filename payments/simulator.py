"""
payments/simulator.py
Simulateur de paiements pour le developpement et les tests.
Simule MTN Money, Airtel Money, PayPal et CinetPay (carte bancaire).
"""

import uuid
import time
import random
from decimal import Decimal
from django.utils import timezone


# ─── Numeros de test qui declenchent des scenarios specifiques ─────────────────
# MTN Money
MTN_TEST_NUMBERS = {
    '+242060000001': 'success',      # Paiement reussi
    '+242060000002': 'insufficient', # Solde insuffisant
    '+242060000003': 'timeout',      # Delai depasse (pas de reponse USSD)
    '+242060000004': 'cancelled',    # Client annule sur son telephone
}

# Airtel Money
AIRTEL_TEST_NUMBERS = {
    '+242050000001': 'success',
    '+242050000002': 'insufficient',
    '+242050000003': 'timeout',
    '+242050000004': 'cancelled',
}

# Cartes de test (style Stripe)
TEST_CARDS = {
    '4111111111111111': 'success',   # Visa - succes
    '4000000000000002': 'declined',  # Visa - refusee
    '4000000000009995': 'insufficient', # Visa - fonds insuffisants
    '5500000000000004': 'success',   # Mastercard - succes
}

# Comptes PayPal de test
PAYPAL_TEST_ACCOUNTS = {
    'buyer@test.com': 'success',
    'fail@test.com':  'failed',
}


def _fake_transaction_id(prefix='SIM'):
    """Genere un ID de transaction simule."""
    return f"{prefix}-{uuid.uuid4().hex[:12].upper()}"

def _fake_delay(min_ms=500, max_ms=2000):
    """Simule un delai reseau (en dev seulement)."""
    pass  # On ne bloque pas le thread en prod-like


# ─── Simulateur MTN Mobile Money ──────────────────────────────────────────────

class MTNMoneySimulator:
    """
    Simule l'API MTN MoMo Collections.
    En production : appels vers https://sandbox.momodeveloper.mtn.com
    """

    OPERATOR = 'MTN'

    def initiate_payment(self, phone_number, amount, currency, reference, description):
        """
        Initie une demande de paiement USSD push.
        En production : POST /collection/v1_0/requesttopay
        Retourne : {'status': 'PENDING', 'financial_transaction_id': '...', 'external_id': '...'}
        """
        # Normaliser le numero
        phone = phone_number.replace(' ', '').replace('-', '')
        if not phone.startswith('+'):
            phone = '+242' + phone

        financial_tx_id = _fake_transaction_id('MTN')
        external_id     = _fake_transaction_id('EXT')

        # Determiner le scenario selon le numero
        scenario = MTN_TEST_NUMBERS.get(phone, 'success')
        # Pour les vrais numeros non listed, simuler un succes 85% du temps
        if phone not in MTN_TEST_NUMBERS:
            scenario = random.choices(
                ['success', 'insufficient', 'timeout'],
                weights=[85, 10, 5]
            )[0]

        return {
            'status':               'PENDING',
            'financial_transaction_id': financial_tx_id,
            'external_id':          external_id,
            'phone':                phone,
            'amount':               str(amount),
            'currency':             currency,
            'scenario':             scenario,   # Utilise par check_payment_status
            'initiated_at':         timezone.now().isoformat(),
        }

    def check_payment_status(self, financial_tx_id, scenario='success'):
        """
        Verifie le statut d'un paiement.
        En production : GET /collection/v1_0/requesttopay/{referenceId}
        """
        status_map = {
            'success':      ('SUCCESSFUL', 'Paiement accepte par le client'),
            'insufficient': ('FAILED',     'Solde insuffisant'),
            'timeout':      ('FAILED',     'Delai de reponse USSD depasse'),
            'cancelled':    ('FAILED',     'Paiement annule par le client'),
        }
        ussd_status, reason = status_map.get(scenario, ('SUCCESSFUL', 'OK'))

        return {
            'financial_transaction_id': financial_tx_id,
            'status':  ussd_status,
            'reason':  reason,
            'checked_at': timezone.now().isoformat(),
        }

    def get_account_balance(self):
        """Solde du compte marchand. En production : GET /collection/v1_0/account/balance"""
        return {'availableBalance': '1250000', 'currency': 'XAF'}


# ─── Simulateur Airtel Money ──────────────────────────────────────────────────

class AirtelMoneySimulator:
    """
    Simule l'API Airtel Africa Collections.
    En production : appels vers https://openapi.airtel.africa
    """

    OPERATOR = 'AIRTEL'

    def get_access_token(self):
        """
        Obtenir un token d'acces OAuth2.
        En production : POST /auth/oauth2/token
        """
        return {
            'access_token': f"sim_token_{uuid.uuid4().hex}",
            'token_type':   'Bearer',
            'expires_in':   3600,
        }

    def initiate_payment(self, phone_number, amount, currency, reference):
        """
        Initie un paiement USSD push.
        En production : POST /merchant/v2/payments/
        """
        phone = phone_number.replace(' ', '').replace('-', '')
        if not phone.startswith('+'):
            phone = '+242' + phone

        transaction_id = _fake_transaction_id('AIR')
        scenario = AIRTEL_TEST_NUMBERS.get(phone, 'success')
        if phone not in AIRTEL_TEST_NUMBERS:
            scenario = random.choices(
                ['success', 'insufficient', 'timeout'],
                weights=[82, 12, 6]
            )[0]

        return {
            'status':   'DP_INITITATED',  # Statut reel Airtel
            'transaction': {
                'id':       transaction_id,
                'status':   'TIP',         # Transaction In Progress
                'message':  'Demande envoyee au telephone du client',
            },
            'phone':    phone,
            'scenario': scenario,
        }

    def check_payment_status(self, transaction_id, scenario='success'):
        """
        Verifie le statut.
        En production : GET /standard/v1/payments/{transaction_id}
        """
        if scenario == 'success':
            return {
                'status': 'TS',  # Transaction Successful
                'transaction': {
                    'id':      transaction_id,
                    'status':  'TS',
                    'message': 'Paiement effectue avec succes',
                    'airtel_money_id': _fake_transaction_id('AM'),
                }
            }
        else:
            messages_map = {
                'insufficient': 'Fonds insuffisants sur le compte Airtel Money',
                'timeout':      'Le client n\'a pas repondu a la demande USSD',
                'cancelled':    'Le client a refuse le paiement',
            }
            return {
                'status': 'TF',  # Transaction Failed
                'transaction': {
                    'id':      transaction_id,
                    'status':  'TF',
                    'message': messages_map.get(scenario, 'Echec du paiement'),
                }
            }


# ─── Simulateur PayPal ────────────────────────────────────────────────────────

class PayPalSimulator:
    """
    Simule l'API PayPal REST v2.
    En production : appels vers https://api-m.sandbox.paypal.com
    """

    def create_order(self, amount_xaf, booking_reference):
        """
        Cree un ordre PayPal.
        En production : POST /v2/checkout/orders
        XAF non supporte par PayPal -> conversion en USD (taux simule)
        """
        # Taux de conversion simule : 1 USD = 600 XAF (approximatif)
        amount_usd = round(float(amount_xaf) / 600, 2)

        order_id = _fake_transaction_id('PAY')

        return {
            'id':     order_id,
            'status': 'CREATED',
            'amount_usd':  amount_usd,
            'amount_xaf':  str(amount_xaf),
            'links': [
                {
                    'rel':    'approve',
                    'href':   f'/paiements/paypal/approuver/{order_id}/',
                    'method': 'GET',
                },
                {
                    'rel':    'capture',
                    'href':   f'/paiements/paypal/capturer/{order_id}/',
                    'method': 'POST',
                }
            ],
            'created_at': timezone.now().isoformat(),
        }

    def capture_order(self, order_id, payer_email='buyer@test.com'):
        """
        Capture (finalise) un ordre PayPal apres approbation.
        En production : POST /v2/checkout/orders/{id}/capture
        """
        scenario = PAYPAL_TEST_ACCOUNTS.get(payer_email, 'success')

        if scenario == 'success':
            capture_id = _fake_transaction_id('CAP')
            return {
                'status':    'COMPLETED',
                'id':        order_id,
                'purchase_units': [{
                    'payments': {
                        'captures': [{
                            'id':     capture_id,
                            'status': 'COMPLETED',
                        }]
                    }
                }],
                'payer': {
                    'email_address': payer_email,
                    'payer_id':      _fake_transaction_id('PYR'),
                }
            }
        else:
            return {
                'status': 'FAILED',
                'id':     order_id,
                'error':  'INSTRUMENT_DECLINED',
            }


# ─── Simulateur CinetPay (Carte bancaire) ─────────────────────────────────────

class CinetPaySimulator:
    """
    Simule l'API CinetPay pour les paiements par carte.
    En production : appels vers https://api-checkout.cinetpay.com/v2
    CinetPay supporte XAF, Visa, Mastercard en Afrique centrale.
    """

    def initialize_payment(self, amount, transaction_id, booking_ref, return_url, notify_url):
        """
        Initialise un paiement CinetPay.
        En production : POST /payment
        Retourne une URL de paiement.
        """
        payment_token = _fake_transaction_id('CPT')

        return {
            'code':    '201',
            'message': 'CREATED',
            'data': {
                'payment_token': payment_token,
                'payment_url':   f'/paiements/carte/checkout/{payment_token}/',
            }
        }

    def verify_payment(self, transaction_id, card_number='4111111111111111'):
        """
        Verifie le statut d'un paiement apres retour de la page de paiement.
        En production : POST /payment/check
        """
        scenario = TEST_CARDS.get(card_number, 'success')

        if scenario == 'success':
            return {
                'code':    '00',
                'message': 'SUCCES',
                'data': {
                    'status':          'ACCEPTED',
                    'transaction_id':  transaction_id,
                    'amount':          None,
                    'payment_method':  'CREDIT_CARD',
                    'payment_date':    timezone.now().isoformat(),
                    'operator_id':     _fake_transaction_id('OPR'),
                }
            }
        else:
            messages_map = {
                'declined':     'Carte refusee par la banque',
                'insufficient': 'Fonds insuffisants sur la carte',
            }
            return {
                'code':    '604',
                'message': messages_map.get(scenario, 'Paiement refuse'),
                'data': {
                    'status': 'REFUSED',
                    'transaction_id': transaction_id,
                }
            }


# ─── Instance globale des simulateurs ─────────────────────────────────────────
# En production : remplacer par les vrais clients API

mtn_simulator    = MTNMoneySimulator()
airtel_simulator = AirtelMoneySimulator()
paypal_simulator = PayPalSimulator()
cinetpay_simulator = CinetPaySimulator()