import os

import main
from unittest.mock import patch, Mock

import pytest


def test_to_bkk_adds_seven_hours_to_utc():
    assert main._to_bkk('2019-09-16 12:37:30') == '2019-09-16 19:37:30'


def test_to_bkk_handles_slash_date_format():
    assert main._to_bkk('16/09/2019 12:37:30') == '2019-09-16 19:37:30'


def test_to_bkk_returns_original_string_when_unparseable():
    assert main._to_bkk('not-a-date') == 'not-a-date'


def test_load_env_file_sets_env_vars(tmp_path, monkeypatch):
    env_file = tmp_path / '.env'
    env_file.write_text('GPS_API_TOKEN=from-file\n# comment\nEMPTY_LINE_ABOVE=1\n')
    monkeypatch.delenv('GPS_API_TOKEN', raising=False)

    main.load_env_file(str(env_file))

    assert os.environ['GPS_API_TOKEN'] == 'from-file'


def test_load_env_file_does_not_overwrite_existing_env(tmp_path, monkeypatch):
    env_file = tmp_path / '.env'
    env_file.write_text('GPS_API_TOKEN=from-file\n')
    monkeypatch.setenv('GPS_API_TOKEN', 'from-real-env')

    main.load_env_file(str(env_file))

    assert os.environ['GPS_API_TOKEN'] == 'from-real-env'


def test_load_env_file_missing_file_is_a_noop(tmp_path):
    missing = tmp_path / 'does-not-exist.env'
    main.load_env_file(str(missing))  # must not raise


def test_build_payload_maps_known_gps_id_and_running_status():
    records = [{
        'gps_id': 'A1',
        'lat': 13.5,
        'lon': 100.9,
        'gps_speed': 45,
        'time': '2019-09-16 12:37:30',
    }]
    result = main.build_payload(records, {'A1': '71-0047'})

    assert result == [{
        'gps_id': 'A1',
        'plate_master': '71-0047',
        'plate_type': 'H',
        'gps_vendor': 'dtc',
        'current_latlng': '13.5,100.9',
        'gps_updated_at': '2019-09-16 19:37:30',
        'status': 'วิ่ง',
    }]


def test_build_payload_zero_speed_is_stopped():
    records = [{'gps_id': 'A1', 'lat': 13.5, 'lon': 100.9, 'gps_speed': 0, 'time': '2019-09-16 12:37:30'}]
    result = main.build_payload(records, {'A1': '71-0047'})
    assert result[0]['status'] == 'หยุด'


def test_build_payload_skips_gps_id_not_in_map():
    records = [{'gps_id': 'UNKNOWN', 'lat': 1, 'lon': 2, 'gps_speed': 0, 'time': '2019-09-16 12:37:30'}]
    result = main.build_payload(records, {'A1': '71-0047'})
    assert result == []


def test_build_payload_missing_latlng_becomes_empty_string():
    records = [{'gps_id': 'A1', 'lat': None, 'lon': None, 'gps_speed': 0, 'time': '2019-09-16 12:37:30'}]
    result = main.build_payload(records, {'A1': '71-0047'})
    assert result[0]['current_latlng'] == ''


def test_build_payload_string_speed_zero_is_stopped():
    records = [{'gps_id': 'A1', 'lat': 13.5, 'lon': 100.9, 'gps_speed': '0', 'time': '2019-09-16 12:37:30'}]
    result = main.build_payload(records, {'A1': '71-0047'})
    assert result[0]['status'] == 'หยุด'


def test_build_payload_zero_coordinate_is_not_treated_as_missing():
    records = [{'gps_id': 'A1', 'lat': 0.0, 'lon': 0.0, 'gps_speed': 45, 'time': '2019-09-16 12:37:30'}]
    result = main.build_payload(records, {'A1': '71-0047'})
    assert result[0]['current_latlng'] == '0.0,0.0'


def _mock_response(json_body):
    resp = Mock()
    resp.raise_for_status = Mock()
    resp.json.return_value = json_body
    return resp


def test_fetch_gps_batch_returns_data_list_on_success():
    body = {'error': False, 'status': '200', 'message': 'ok', 'count': 1,
             'data': [{'gps_id': 'A1', 'lat': 1, 'lon': 2, 'gps_speed': 0, 'time': '2019-09-16 12:37:30'}]}
    with patch('main.requests.post', return_value=_mock_response(body)) as mock_post:
        result = main.fetch_gps_batch('tok123', ['A1'])

    assert result == body['data']
    mock_post.assert_called_once_with(
        main.DTC_API_URL,
        json={'api_token_key': 'tok123', 'gps_list': ['A1']},
        headers={'Content-Type': 'application/json'},
        timeout=main.TIMEOUT,
    )


def test_fetch_gps_batch_raises_when_error_flag_true():
    body = {'error': True, 'status': '500', 'message': 'bad token', 'data': []}
    with patch('main.requests.post', return_value=_mock_response(body)):
        with pytest.raises(RuntimeError, match='bad token'):
            main.fetch_gps_batch('bad-token', ['A1'])


def test_fetch_gps_batch_raises_when_status_not_200():
    body = {'error': False, 'status': '401', 'message': 'unauthorized', 'data': []}
    with patch('main.requests.post', return_value=_mock_response(body)):
        with pytest.raises(RuntimeError, match='unauthorized'):
            main.fetch_gps_batch('tok123', ['A1'])


def test_fetch_gps_batch_raises_when_data_not_a_list():
    body = {'error': False, 'status': '200', 'message': 'ok', 'data': 'oops'}
    with patch('main.requests.post', return_value=_mock_response(body)):
        with pytest.raises(RuntimeError, match='Unexpected DTC response shape'):
            main.fetch_gps_batch('tok123', ['A1'])


import requests as requests_module


def test_post_to_backend_sends_payload_and_logs_summary(caplog):
    resp = Mock()
    resp.raise_for_status = Mock()
    resp.status_code = 200
    resp.text = '[{"gps_updated_at": "2019-09-16 19:37:30"}]'
    resp.json.return_value = [{'gps_updated_at': '2019-09-16 19:37:30'}]

    payload = [{'gps_id': 'A1', 'plate_master': '71-0047'}]

    with caplog.at_level('INFO'):
        with patch('main.requests.post', return_value=resp) as mock_post:
            main.post_to_backend(payload)

    mock_post.assert_called_once_with(
        main.BACKEND_URL,
        json=payload,
        headers={'Content-Type': 'application/json'},
        timeout=30,
    )
    assert 'sent=1, updated=1' in caplog.text


def test_post_to_backend_propagates_http_errors():
    resp = Mock()
    resp.raise_for_status = Mock(side_effect=requests_module.HTTPError('500 error'))

    with patch('main.requests.post', return_value=resp):
        with pytest.raises(requests_module.HTTPError):
            main.post_to_backend([{'gps_id': 'A1'}])


def test_main_exits_when_token_missing(monkeypatch):
    monkeypatch.delenv('GPS_API_TOKEN', raising=False)
    monkeypatch.chdir(os.path.dirname(os.path.abspath(main.__file__)) + '/tests')  # no .env here
    with pytest.raises(SystemExit):
        main.main()


def test_main_happy_path_fetches_and_posts(monkeypatch):
    monkeypatch.setenv('GPS_API_TOKEN', 'tok123')

    dtc_resp = _mock_response({
        'error': False, 'status': '200', 'message': 'ok', 'count': 1,
        'data': [{
            'gps_id': 'c01000850100000135', 'lat': 13.5, 'lon': 100.9,
            'gps_speed': 0, 'time': '2019-09-16 12:37:30',
        }],
    })
    backend_resp = Mock()
    backend_resp.raise_for_status = Mock()
    backend_resp.status_code = 200
    backend_resp.text = '[{"gps_updated_at": "2019-09-16 19:37:30"}]'
    backend_resp.json.return_value = [{'gps_updated_at': '2019-09-16 19:37:30'}]

    def fake_post(url, json, headers, timeout):
        if url == main.DTC_API_URL:
            return dtc_resp
        if url == main.BACKEND_URL:
            return backend_resp
        raise AssertionError(f'unexpected url {url}')

    with patch('main.requests.post', side_effect=fake_post) as mock_post:
        main.main()

    assert mock_post.call_count == 2


def test_main_skips_backend_post_when_no_records_map(monkeypatch):
    monkeypatch.setenv('GPS_API_TOKEN', 'tok123')

    dtc_resp = _mock_response({
        'error': False, 'status': '200', 'message': 'ok', 'count': 1,
        'data': [{'gps_id': 'UNMAPPED', 'lat': 1, 'lon': 2, 'gps_speed': 0, 'time': '2019-09-16 12:37:30'}],
    })

    with patch('main.requests.post', return_value=dtc_resp) as mock_post:
        with pytest.raises(SystemExit):
            main.main()

    assert mock_post.call_count == 1  # only the DTC call, backend never hit
