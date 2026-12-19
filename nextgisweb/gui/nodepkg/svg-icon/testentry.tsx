/** @testentry react */
import { Col, Flex, Row, Typography } from "@nextgisweb/gui/antd";
import * as blueprint from "@nextgisweb/resource/blueprint";
import type { ResourceCls } from "@nextgisweb/resource/type/api";

import { SvgIcon } from "./SvgIcon";

const SvgIconTest = () => {
  return (
    <Flex vertical gap="middle">
      <Typography.Title level={4}>
        All available resource icons
      </Typography.Title>

      <Row gutter={[16, 16]}>
        {Object.entries(blueprint.resources).map(([cls, { label }]) => {
          const icon = blueprint.resourceIconId(cls as ResourceCls);

          return (
            <Col key={cls} xs={24} sm={12} md={8} xl={6}>
              <Flex align="center" gap="middle">
                <SvgIcon icon={icon} size="large" />

                <Flex vertical>
                  <Typography.Text>{label}</Typography.Text>
                  <Typography.Text type="secondary">
                    {`<SvgIcon icon="${icon}" />`}
                  </Typography.Text>
                </Flex>
              </Flex>
            </Col>
          );
        })}
      </Row>
    </Flex>
  );
};

export default SvgIconTest;
