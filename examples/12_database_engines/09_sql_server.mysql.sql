-- pages(): how many pages the server has looked at since it was started
CREATE FUNCTION pages() RETURNS BIGINT READS SQL DATA
RETURN (SELECT variable_value FROM performance_schema.global_status
        WHERE variable_name = 'Innodb_buffer_pool_read_requests');
